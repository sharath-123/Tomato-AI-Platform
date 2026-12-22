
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

# One circuit breaker per provider.
PROVIDER_CIRCUITS = {}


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

        # Do not send requests to an open circuit.
        if not circuit.allow_request():
            errors.append(f"{provider_name}: circuit is open")
            continue

        # Chaos testing: simulate provider failure.
        if chaos_provider == provider_name:
            circuit.record_failure()
            errors.append(f"{provider_name}: simulated failure")
            continue

        for attempt in range(MAX_RETRIES):
            start = perf_counter()

            try:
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
                circuit.record_failure()

                errors.append(
                    f"{provider_name} attempt {attempt + 1}: "
                    f"{type(exc).__name__}"
                )

                # Stop retrying if the circuit has opened.
                if not circuit.allow_request():
                    break

                if attempt < MAX_RETRIES - 1:
                    await asyncio.sleep(0.5 * (2 ** attempt))

    raise RuntimeError(
        "All providers failed: " + "; ".join(errors)
    )
