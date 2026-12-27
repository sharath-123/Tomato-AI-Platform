import logging

logger = logging.getLogger(__name__)
import asyncio
from time import perf_counter

from services.gateway.app.providers.registry import (
    get_provider,
    get_provider_names,
)
from services.gateway.app.routing.engine import record_latency
from services.gateway.app.routing.circuit_breaker import CircuitBreaker


MAX_RETRIES = 2
REQUEST_TIMEOUT_SECONDS = 30
BASE_BACKOFF_SECONDS = 0.5

# One circuit breaker per provider.
PROVIDER_CIRCUITS: dict[str, CircuitBreaker] = {}


def get_provider_circuit(provider_name: str) -> CircuitBreaker:
    """Get or create a circuit breaker for a provider."""
    if provider_name not in PROVIDER_CIRCUITS:
        PROVIDER_CIRCUITS[provider_name] = CircuitBreaker(
            failure_threshold=3,
            recovery_timeout=30,
        )

    return PROVIDER_CIRCUITS[provider_name]


async def execute_with_fallback(
    messages: list[dict],
    preferred_provider: str,
    generation_options: dict,
    chaos_provider: str | None = None,
):
    available = get_provider_names()

    if preferred_provider not in available:
        raise RuntimeError("Preferred provider is unavailable")

    provider_order = [
        preferred_provider,
        *[
            name for name in available
            if name != preferred_provider
        ],
    ]

    errors = []

    for provider_name in provider_order:
        provider = get_provider(provider_name)

        if provider is None:
            continue

        circuit = get_provider_circuit(provider_name)

        # Check circuit availability before attempting a request.
        if not circuit.allow_request():
            errors.append(f"{provider_name}: circuit is open")
            continue

        for attempt in range(MAX_RETRIES):
            start = perf_counter()

            try:
                # Chaos testing: simulate provider failure.
                if chaos_provider == provider_name:
                    raise RuntimeError("Simulated provider failure")

                response = await asyncio.wait_for(
                    provider.chat_completion(
                        messages=messages,
                        **generation_options,
                    ),
                    timeout=REQUEST_TIMEOUT_SECONDS,
                )

                latency_ms = (
                    perf_counter() - start
                ) * 1000

                record_latency(provider_name, latency_ms)
                circuit.record_success()

                return response, provider_name

            
            except Exception as exc:
                latency_ms = (
                    perf_counter() - start
                ) * 1000

                record_latency(provider_name, latency_ms)
                circuit.record_failure()

                status_code = getattr(exc, "status_code", None)
                error_code = getattr(exc, "code", None)

                logger.warning(
                    "Provider request failed | "
                    "provider=%s | attempt=%s/%s | "
                    "error_type=%s | status_code=%s | "
                    "error_code=%s",
                    provider_name,
                    attempt + 1,
                    MAX_RETRIES,
                    type(exc).__name__,
                    status_code,
                    error_code,
                )

                errors.append(
                    f"{provider_name} attempt {attempt + 1}: "
                    f"{type(exc).__name__} "
                    f"(status={status_code})"
                )

                # Do not continue retrying an open circuit.
                if attempt < MAX_RETRIES - 1:
                    if not circuit.allow_request():
                        break

                    await asyncio.sleep(
                        BASE_BACKOFF_SECONDS * (2 ** attempt)
                    )

    raise RuntimeError(
        "All providers failed: " + "; ".join(errors)
    )
