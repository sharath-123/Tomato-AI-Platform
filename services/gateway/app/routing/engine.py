from services.gateway.app.providers.registry import(
    get_provider,
    get_provider_names,
)

PROVIDER_COST_SCORES = {
    "gemini" : 1.0,
    "groq" : 1.5,
}

#preferred provider for quality routing
QUALITY_ROUTING = ["gemini", "groq"]

PROVIDER_LATENCIES = {}

def record_latency(provider_name: str, latency_ms: float):
    previous = PROVIDER_LATENCIES.get(provider_name)

    if previous is None:
        PROVIDER_LATENCIES[provider_name] = latency_ms
    else :
        PROVIDER_LATENCIES[provider_name] = (
            0.7 * previous + 0.3 * latency_ms
        )

def select_provider(policy: str) -> str:
    available = get_provider_names()

    if not available:
        raise RuntimeError("No LLM Providers are configured")

    if policy == "cheapest" :
        return min(
            available,
            key = lambda name: PROVIDER_COST_SCORES.get(name, float("inf")),
        )

    if policy == "fastest":
        measured = [
            name for name in available
            if name in PROVIDER_LATENCIES
        ]

        if measured:
            return min(
                measured,
                key=lambda name: PROVIDER_LATENCIES[name],
            )

        # No measurements yet: use quality priority as a safe default.
        for name in QUALITY_ROUTING:
            if name in available:
                return name

        return available[0]

    if policy == "quality" :
        for provider in QUALITY_ROUTING:
            if provider in available:
                return provider

        return available[0]

    raise ValueError(f"Unsupported routing policy: {policy}")