import asyncio
import json
from time import perf_counter, time
from uuid import uuid4

from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jsonschema import Draft202012Validator, SchemaError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from services.gateway.app.core.budget_tracker import (
    BudgetExceededError,
    release_budget,
    reserve_budget,
    settle_budget,
)
from services.gateway.app.core.config import settings
from services.gateway.app.core.cost_calculator import calculate_cost_inr
from services.gateway.app.core.trace_publisher import publish_trace
from services.gateway.app.core.cost_estimator import estimate_request_cost
from services.gateway.app.core.database import get_db
from services.gateway.app.core.provider_pricing import get_provider_pricing
from services.gateway.app.core.rate_limiter import check_rate_limit
from services.gateway.app.core.security import hash_api_key
from services.gateway.app.middleware.json_repair import (
    JSONRepairError,
    validate_and_repair_response,
)

from services.gateway.app.middleware.pii_redactor import redact_messages
from services.gateway.app.middleware.topic_guard import find_blocked_topic
from services.gateway.app.models.team import APIKey, Team
from services.gateway.app.providers.registry import (
    get_provider,
    get_provider_names,
    get_mock_provider,
)
from services.gateway.app.routing.engine import record_latency, select_provider
from services.gateway.app.routing.resilience import execute_with_fallback
import logging
from services.gateway.app.cache.semantic_cache import SemanticCache


router = APIRouter(prefix="/v1", tags=["LLM Gateway"])
bearer_scheme = HTTPBearer(auto_error=False)
logger = logging.getLogger(__name__)

semantic_cache = SemanticCache()

_cache_initialized = False
_cache_init_lock = asyncio.Lock()


async def ensure_cache_initialized():
    global _cache_initialized

    if _cache_initialized:
        return

    async with _cache_init_lock:
        if not _cache_initialized:
            await semantic_cache.initialize()
            _cache_initialized = True
DEFAULT_MAX_TOKENS = 1024


@router.post("/chat/completions")
async def chat_completions(
    payload: dict,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
    x_tomato_chaos: str | None = Header(default=None),
):
    """OpenAI-compatible chat endpoint with team guardrails and billing."""

    # FastAPI injects the header value during HTTP requests. Normalizing here
    # also keeps direct endpoint calls in tests from receiving a Header object.
    if not isinstance(x_tomato_chaos, str):
        x_tomato_chaos = None

    # 1. Authenticate the team.
    if credentials is None:
        raise HTTPException(status_code=401, detail="Missing or invalid API key")

    key_hash = hash_api_key(credentials.credentials)
    key_result = await db.execute(
        select(APIKey).where(
            APIKey.key_hash == key_hash,
            APIKey.is_active.is_(True),
        )
    )
    api_key = key_result.scalar_one_or_none()
    if api_key is None:
        raise HTTPException(status_code=401, detail="Invalid API key")

    team_result = await db.execute(select(Team).where(Team.id == api_key.team_id))
    team = team_result.scalar_one_or_none()
    if team is None:
        raise HTTPException(status_code=401, detail="Team not found")
    # Release the DB connection after authentication.
    close_db_session = getattr(db, "close", None)
    if close_db_session is not None:
        await close_db_session()

    # 2. Validate and sanitize the input before policy checks or provider calls.
    messages = payload.get("messages")
    if not isinstance(messages, list) or not messages:
        raise HTTPException(
            status_code=400,
            detail="messages must be a non-empty array",
        )

    messages = redact_messages(messages)
    blocked_topic = find_blocked_topic(
        messages=messages,
        blocked_topics=team.blocked_topics or [],
    )
    if blocked_topic:
        raise HTTPException(
            status_code=403,
            detail="Request contains a topic restricted by your team policy",
        )

    # 3. Enforce the team's rolling RPM limit.
    try:
        rate_limit = await check_rate_limit(
            team_id=team.id,
            rpm_limit=team.rpm_limit,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail="Rate limiting service unavailable",
        ) from exc

    if not rate_limit["allowed"]:
        raise HTTPException(
            status_code=429,
            detail={
                "message": "Team request rate limit exceeded",
                "limit": rate_limit["limit"],
                "used": rate_limit["used"],
                "retry_after_seconds": rate_limit["retry_after_seconds"],
            },
            headers={
                "Retry-After": str(rate_limit["retry_after_seconds"]),
                "X-RateLimit-Limit": str(rate_limit["limit"]),
                "X-RateLimit-Remaining": "0",
                "X-RateLimit-Used": str(rate_limit["used"]),
            },
        )

    rate_headers = {
        "X-RateLimit-Limit": str(rate_limit["limit"]),
        "X-RateLimit-Remaining": str(rate_limit["remaining"]),
        "X-RateLimit-Used": str(rate_limit["used"]),
    }

    # 4. Resolve the requested model/provider.
    requested_model = payload.get("model", "auto")
    available_providers = get_provider_names()
    is_mock_request = requested_model == "mock"

    if is_mock_request:
        if not settings.mock_provider_enabled:
            raise HTTPException(
                status_code=403,
                detail="Mock provider is disabled",
            )

        if payload.get("stream", False):
            raise HTTPException(
                status_code=400,
                detail="Mock streaming is not enabled in this test mode",
            )

        provider = get_mock_provider()

        if provider is None:
            raise HTTPException(
                status_code=503,
                detail="Mock provider unavailable",
            )

        provider_name = "mock"

    elif requested_model == "auto":
        try:
            provider_name = select_provider(team.routing_policy)
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    elif requested_model in available_providers:
        provider_name = requested_model

    else:
        provider_name = next(
            (
                name
                for name in available_providers
                if (candidate := get_provider(name)) is not None
                and candidate.model == requested_model
            ),
            None,
        )

    if not is_mock_request:
        if provider_name is None:
            raise HTTPException(
                status_code=400,
                detail="Unsupported model",
            )

        provider = get_provider(provider_name)

    if provider is None:
        raise HTTPException(
            status_code=503,
            detail="Provider unavailable",
        )


    # 5. Keep the supported OpenAI generation parameters.
    allowed_parameters = {
        "temperature",
        "top_p",
        "max_tokens",
        "stop",
        "tools",
        "tool_choice",
        "response_format",
    }
    generation_options = {
        key: value for key, value in payload.items() if key in allowed_parameters
    }

    # Validate a supplied JSON Schema before making any provider request.
    response_format = generation_options.get("response_format")
    json_schema = None
    if isinstance(response_format, dict) and response_format.get("type") == "json_schema":
        schema_config = response_format.get("json_schema") or {}
        json_schema = schema_config.get("schema") if isinstance(schema_config, dict) else None
        if not isinstance(json_schema, dict):
            raise HTTPException(status_code=400, detail="A valid JSON Schema is required")
        try:
            Draft202012Validator.check_schema(json_schema)
        except SchemaError as exc:
            raise HTTPException(status_code=400, detail="Invalid JSON Schema") from exc

    max_tokens = generation_options.get("max_tokens", DEFAULT_MAX_TOKENS)
    if (
        not isinstance(max_tokens, int)
        or isinstance(max_tokens, bool)
        or max_tokens < 1
    ):
        raise HTTPException(
            status_code=400,
            detail="max_tokens must be a positive integer",
        )
    generation_options["max_tokens"] = max_tokens

    # 6. Validate the evaluator chaos header.
    chaos_provider = None
    if x_tomato_chaos:
        prefix = "fail-provider="
        if not x_tomato_chaos.startswith(prefix):
            raise HTTPException(status_code=400, detail="Invalid X-Tomato-Chaos header")
        chaos_provider = x_tomato_chaos[len(prefix):].strip()
        if chaos_provider not in available_providers:
            raise HTTPException(status_code=400, detail="Unknown chaos provider")

    if payload.get("stream", False) and json_schema is not None:
        raise HTTPException(
            status_code=400,
            detail="Streaming JSON Schema responses are not currently supported",
        )

    # 7. Streaming path. Streaming fallback is not implemented here; the
    # selected provider is used and the reservation is settled in generator cleanup.
    if payload.get("stream", False):
        try:
            stream_estimates = {
                name: estimate_request_cost(name, messages, max_tokens)
                for name in available_providers
            }
            stream_reservation_amount = max(stream_estimates.values())
        except (ValueError, KeyError) as exc:
            raise HTTPException(
                status_code=503,
                detail="Provider pricing is not configured correctly",
            ) from exc

        try:
            stream_reservation_id = await reserve_budget(
                team_id=team.id,
                amount_inr=stream_reservation_amount,
            )
        except BudgetExceededError as exc:
            raise HTTPException(
                status_code=402,
                detail="Team budget exceeded. Please increase your budget.",
            ) from exc

        async def generate_stream():
            stream_id = f"chatcmpl-{uuid4()}"
            created = int(time())
            started_at = perf_counter()
            final_usage = None
            stream_completed = False

            try:
                async for chunk in provider.stream_chat_completion(
                    messages=messages,
                    **generation_options,
                ):
                    usage = chunk.get("usage")
                    if usage is not None:
                        final_usage = usage

                    chunk["id"] = stream_id
                    chunk["created"] = created
                    chunk["model"] = requested_model
                    chunk["object"] = "chat.completion.chunk"
                    chunk["tomato"] = {
                        "team_id": team.id,
                        "provider": provider_name,
                    }
                    yield f"data: {json.dumps(chunk)}\n\n"

                stream_completed = True
            except asyncio.CancelledError:
                raise
            except Exception:
                error = {
                    "error": {
                        "message": "Streaming provider request failed",
                        "type": "provider_error",
                    }
                }
                yield f"data: {json.dumps(error)}\n\n"
            finally:
                record_latency(provider_name, (perf_counter() - started_at) * 1000)
                prompt_tokens = None
                completion_tokens = None

                try:
                    if not final_usage:
                        raise ValueError("Final streaming usage unavailable")
                    prompt_tokens = final_usage.get("prompt_tokens")
                    completion_tokens = final_usage.get("completion_tokens")
                    if (
                        isinstance(prompt_tokens, bool)
                        or isinstance(completion_tokens, bool)
                        or not isinstance(prompt_tokens, int)
                        or not isinstance(completion_tokens, int)
                        or prompt_tokens < 0
                        or completion_tokens < 0
                    ):
                        raise ValueError("Invalid streaming usage data")

                    pricing = get_provider_pricing(provider_name)
                    actual_cost = calculate_cost_inr(
                        prompt_tokens=prompt_tokens,
                        completion_tokens=completion_tokens,
                        input_price_per_million=pricing["input"],
                        output_price_per_million=pricing["output"],
                    )
                except (ValueError, KeyError, TypeError):
                    actual_cost = stream_estimates[provider_name]

                try:
                    if stream_reservation_id:
                        await asyncio.shield(
                            settle_budget(
                                reservation_id=stream_reservation_id,
                                actual_cost_inr=actual_cost,
                            )
                        )
                except Exception:
                    # Keep the reservation for later reconciliation; do not release it.
                    pass

            if stream_completed:
                yield "data: [DONE]\n\n"

        return StreamingResponse(
            generate_stream(),
            media_type="text/event-stream",
            headers={
                **rate_headers,
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

        # 7.5 Semantic cache lookup.
    #
    # Initially cache only automatic, non-streaming, simple text requests
    # using default generation settings.
    cache_eligible = (
        requested_model == "auto"
        and not payload.get("stream", False)
        and json_schema is None
        and not generation_options.get("tools")
        and "tool_choice" not in generation_options
        and "temperature" not in generation_options
        and "top_p" not in generation_options
        and "stop" not in generation_options
        and max_tokens == DEFAULT_MAX_TOKENS
        and all(
            isinstance(message.get("content"), str)
            for message in messages
        )
    )

    # Include message roles so system and user instructions are
    # represented in the semantic search input.
    cache_prompt = json.dumps(
        messages,
        ensure_ascii=False,
        sort_keys=True,
    )

    if cache_eligible:
        try:
            await ensure_cache_initialized()

            cached = await semantic_cache.get(
                team_id=team.id,
                prompt=cache_prompt,
            )

            if cached is not None:
                logger.info(
                    "Semantic cache hit for team %s",
                    team.id,
                )

                cached_response = {
                    "id": f"chatcmpl-cache-{uuid4()}",
                    "object": "chat.completion",
                    "created": int(time()),
                    "model": requested_model,
                    "choices": [
                        {
                            "index": 0,
                            "message": {
                                "role": "assistant",
                                "content": cached["response"],
                            },
                            "finish_reason": "stop",
                        }
                    ],
                    "usage": {
                        "prompt_tokens": 0,
                        "completion_tokens": 0,
                        "total_tokens": 0,
                    },
                    "tomato": {
                        "team_id": team.id,
                        "provider": cached.get("provider", "cache"),
                        "cache": {
                            "hit": True,
                            "similarity": cached["similarity"],
                        },
                        "billing": {
                            "cost_inr": "0",
                            "billing_source": "semantic_cache",
                            "prompt_tokens": 0,
                            "completion_tokens": 0,
                        },
                    },
                }

                return JSONResponse(
                    content=cached_response,
                    headers=rate_headers,
                )

        except Exception:
            # Cache is an optimization, not a gateway dependency.
            # Continue with the normal provider path on cache errors.
            logger.exception(
                "Semantic cache lookup failed; bypassing cache"
            )

    
    # 8. Estimate the maximum possible charge.
    provider_estimates = {}
    repair_estimates = {}

    if is_mock_request:
        provider_estimates["mock"] = 0.0
        repair_estimates["mock"] = 0.0
        reservation_amount = 0.0
    else:
        try:
            for name in available_providers:
                provider_estimates[name] = estimate_request_cost(
                    provider_name=name,
                    messages=messages,
                    max_tokens=max_tokens,
                )

            reservation_amount = max(provider_estimates.values())

            if json_schema is not None:
                repair_estimate_messages = [
                    *messages,
                    {
                        "role": "assistant",
                        "content": "X" * (max_tokens * 4),
                    },
                    {
                        "role": "user",
                        "content": (
                            "Correct the previous JSON response using this schema:\n"
                            + json.dumps(json_schema, ensure_ascii=False)
                        ),
                    },
                ]

                repair_estimates = {
                    name: estimate_request_cost(
                        provider_name=name,
                        messages=repair_estimate_messages,
                        max_tokens=max_tokens,
                    )
                    for name in available_providers
                }

                reservation_amount = max(
                    provider_estimates[name] + repair_estimates[name]
                    for name in provider_estimates
                )

        except (ValueError, KeyError) as exc:
            raise HTTPException(
                status_code=503,
                detail="Provider pricing is not configured correctly",
            ) from exc


    # Reserve budget before calling any provider.
    try:
        reservation_id = None

        if not is_mock_request:
            reservation_id = await reserve_budget(
                db=db,
                team_id=team.id,
                amount_inr=reservation_amount,
            )

    except BudgetExceededError as exc:
        raise HTTPException(
            status_code=402,
            detail="Team budget exceeded. Please increase your budget.",
        ) from exc

    # 9. Execute with retries/fallback. Release only if no provider succeeds.
    provider_started_at = perf_counter()

    try:
        if is_mock_request:
            response = await provider.chat_completion(
                messages=messages,
                **generation_options,
            )
            actual_provider = "mock"
        else:
            response, actual_provider = await execute_with_fallback(
                messages=messages,
                preferred_provider=provider_name,
                generation_options=generation_options,
                chaos_provider=chaos_provider,
            )

    except Exception as exc:
        failed_provider = (
            get_mock_provider()
            if is_mock_request
            else get_provider(provider_name)
        )

        # Publish metadata for the failed provider execution.
        await publish_trace({
            "request_id": str(uuid4()),
            "team_id": team.id,
            "provider": provider_name,
            "model": (
                failed_provider.model
                if failed_provider
                else requested_model
            ),
            "status": "error",
            "latency_ms": round(
                (perf_counter() - provider_started_at) * 1000,
                2,
            ),
            "prompt_tokens": None,
            "completion_tokens": None,
            "cost_inr": 0,
            "cache_hit": False,
            "error_type": type(exc).__name__,
        })

        try:
            if reservation_id:
                await release_budget(reservation_id)
        except Exception as release_exc:
            raise HTTPException(
                status_code=503,
                detail="Provider failed and budget reservation cleanup failed",
            ) from release_exc

        raise HTTPException(
            status_code=502,
            detail="All provider attempts failed",
        ) from exc


    # 9.5 Validate structured output and perform at most one repair call.
    repair_used = False
    usage_complete = True
    if json_schema is not None:
        actual_provider_instance = (
            get_mock_provider()
            if actual_provider == "mock"
            else get_provider(actual_provider)
        )
        if actual_provider_instance is None:
            # A provider already incurred cost. Keep the reservation for reconciliation.
            raise HTTPException(
                status_code=503,
                detail="Provider unavailable for JSON validation",
            )

        try:
            response, parsed_json, repair_used = await validate_and_repair_response(
                provider=actual_provider_instance,
                messages=messages,
                response=response,
                schema=json_schema,
                generation_options=generation_options,
            )
            response["choices"][0]["message"]["content"] = json.dumps(
                parsed_json,
                ensure_ascii=False,
            )
            usage_complete = response.pop("_tomato_usage_complete", True)
            response["tomato_json"] = {
                "validated": True,
                "repair_used": repair_used,
            }
        except JSONRepairError as exc:
            try:
                if actual_provider == "mock":
                    error_cost = 0.0
                elif exc.usage_complete:
                    pricing = get_provider_pricing(actual_provider)
                    error_cost = calculate_cost_inr(
                        prompt_tokens=exc.usage["prompt_tokens"],
                        completion_tokens=exc.usage["completion_tokens"],
                        input_price_per_million=pricing["input"],
                        output_price_per_million=pricing["output"],
                    )
                else:
                    # Incomplete combined usage: charge the full reserved estimate.
                    error_cost = reservation_amount

                if reservation_id:
                    await settle_budget(
                        reservation_id=reservation_id,
                        actual_cost_inr=error_cost,
                    )
            except Exception as settlement_exc:
                raise HTTPException(
                    status_code=503,
                    detail=(
                        "JSON validation failed and billing settlement "
                        "requires reconciliation"
                    ),
                ) from settlement_exc

            raise HTTPException(
                status_code=502,
                detail=(
                    "Provider response failed JSON validation "
                    "after one repair attempt"
                ),
            ) from exc

    # 10. Calculate the actual charge. Use estimates only when usage is absent
    # or incomplete; do not silently treat incomplete usage as provider usage.
    usage = response.get("usage") or {}
    prompt_tokens = usage.get("prompt_tokens")
    completion_tokens = usage.get("completion_tokens")
    billing_source = "provider_usage"

    if actual_provider == "mock":
        actual_cost = 0.0
        billing_source = "mock_test"
    else:
        try:
            if not usage_complete:
                raise ValueError("Combined provider usage is incomplete")
            if (
                isinstance(prompt_tokens, bool)
                or isinstance(completion_tokens, bool)
                or not isinstance(prompt_tokens, int)
                or not isinstance(completion_tokens, int)
                or prompt_tokens < 0
                or completion_tokens < 0
            ):
                raise ValueError("Provider token usage is unavailable")

            pricing = get_provider_pricing(actual_provider)
            actual_cost = calculate_cost_inr(
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                input_price_per_million=pricing["input"],
                output_price_per_million=pricing["output"],
            )
        except (ValueError, KeyError, TypeError):
            if repair_used:
                actual_cost = (
                    provider_estimates[actual_provider]
                    + repair_estimates[actual_provider]
                )
            else:
                actual_cost = provider_estimates[actual_provider]
            billing_source = "estimated_usage"
            if not usage_complete:
                prompt_tokens = None
                completion_tokens = None

    # 11. Settle the reservation. A failed settlement is not a reason to
# release it because the provider has already completed the work.
    new_spend = getattr(team, "spent_inr", 0)

    try:
        if reservation_id:
            new_spend = await settle_budget(
                reservation_id=reservation_id,
                actual_cost_inr=actual_cost,
            )
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail="Provider succeeded but budget settlement failed",
        ) from exc

    # 12. Return the provider response with Tomato accounting metadata.
    response["model"] = requested_model
    response["tomato"] = {
        "team_id": team.id,
        "provider": actual_provider,
        "billing": {
            "cost_inr": str(actual_cost),
            "team_spend_inr": str(new_spend),
            "billing_source": billing_source,
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
        },
    }

        # 13. Store eligible successful responses in semantic cache.
    if cache_eligible:
        try:
            await ensure_cache_initialized()

            assistant_content = (
                response.get("choices", [{}])[0]
                .get("message", {})
                .get("content")
            )

            if isinstance(assistant_content, str) and assistant_content.strip():
                await semantic_cache.set(
                    team_id=team.id,
                    prompt=cache_prompt,
                    response=assistant_content,
                    provider=actual_provider,
                    model=response.get("model", requested_model),
                )

        except Exception:
            # Cache storage failures must not fail a successful LLM request.
            logger.exception(
                "Semantic cache storage failed for team %s",
                team.id,
            )

    response["tomato"]["cache"] = {
        "hit": False,
        "eligible": cache_eligible,
    }

    # Publish trace metadata asynchronously through Redis Streams.
    actual_provider_instance = (
        get_mock_provider()
        if actual_provider == "mock"
        else get_provider(actual_provider)
    )

    await publish_trace({
        "request_id": str(uuid4()),
        "team_id": team.id,
        "provider": actual_provider,
        "model": (
            actual_provider_instance.model
            if actual_provider_instance
            else requested_model
        ),
        "status": "success",
        "latency_ms": round(
            (perf_counter() - provider_started_at) * 1000,
            2,
        ),
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "cost_inr": float(actual_cost),
        "cache_hit": False,
    })

    return JSONResponse(content=response, headers=rate_headers)
