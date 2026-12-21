
import json
from time import time
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from services.gateway.app.core.database import get_db
from services.gateway.app.core.security import hash_api_key
from services.gateway.app.models.team import APIKey, Team
from services.gateway.app.providers.registry import get_provider, get_provider_names


router = APIRouter(prefix="/v1", tags=["LLM Gateway"])
bearer_scheme = HTTPBearer(auto_error=False)


@router.post("/chat/completions")
async def chat_completions(
    payload: dict,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
):
    # 1. Authenticate the team
    if credentials is None:
        raise HTTPException(status_code=401, detail="Missing or invalid API key")

    key_hash = hash_api_key(credentials.credentials)

    result = await db.execute(
        select(APIKey).where(
            APIKey.key_hash == key_hash,
            APIKey.is_active.is_(True),
        )
    )
    api_key = result.scalar_one_or_none()

    if api_key is None:
        raise HTTPException(status_code=401, detail="Invalid API key")

    team_result = await db.execute(
        select(Team).where(Team.id == api_key.team_id)
    )
    team = team_result.scalar_one_or_none()

    if team is None:
        raise HTTPException(status_code=401, detail="Team not found")

    # 2. Validate request
    messages = payload.get("messages")

    if not isinstance(messages, list) or not messages:
        raise HTTPException(
            status_code=400,
            detail="messages must be a non-empty array",
        )

    requested_model = payload.get("model", "auto")

    # 3. Resolve provider
    if requested_model == "auto":
        provider_name = "gemini"
    elif requested_model in get_provider_names():
        provider_name = requested_model
    else:
        provider_name = next(
            (
                name
                for name in get_provider_names()
                if (
                    candidate := get_provider(name)
                ) is not None
                and candidate.model == requested_model
            ),
            None,
        )

    if provider_name is None:
        raise HTTPException(status_code=400, detail="Unsupported model")

    provider = get_provider(provider_name)

    if provider is None:
        raise HTTPException(status_code=503, detail="Provider unavailable")

    # 4. Generation options
    allowed_parameters = (
        "temperature",
        "top_p",
        "max_tokens",
        "stop",
        "tools",
        "tool_choice",
        "response_format",
    )

    generation_options = {
        key: payload[key]
        for key in allowed_parameters
        if key in payload
    }

    # 5. Streaming response
    if payload.get("stream", False):

        async def generate_stream():
            stream_id = f"chatcmpl-{uuid4()}"
            created = int(time())

            try:
                async for chunk in provider.stream_chat_completion(
                    messages=messages,
                    **generation_options,
                ):
                    chunk["id"] = stream_id
                    chunk["created"] = created
                    chunk["model"] = requested_model
                    chunk["object"] = "chat.completion.chunk"
                    chunk["tomato"] = {
                        "team_id": team.id,
                        "provider": provider_name,
                    }

                    yield f"data: {json.dumps(chunk)}\n\n"

                yield "data: [DONE]\n\n"

            except Exception:
                error = {
                    "error": {
                        "message": "Streaming provider request failed",
                        "type": "provider_error",
                    }
                }
                yield f"data: {json.dumps(error)}\n\n"

        return StreamingResponse(
            generate_stream(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    # 6. Non-streaming response
    try:
        response = await provider.chat_completion(
            messages=messages,
            **generation_options,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Upstream provider request failed: {type(exc).__name__}",
        ) from exc

    response["model"] = requested_model
    response["tomato"] = {
        "team_id": team.id,
        "provider": provider_name,
    }

    return response
