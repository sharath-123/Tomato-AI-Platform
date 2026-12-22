
from services.gateway.app.routing.engine import (
    select_provider,
    record_latency,
    PROVIDER_LATENCIES,
)


def test_quality_routing():
    assert select_provider("quality") in ("gemini", "groq")


def test_cheapest_routing():
    assert select_provider("cheapest") == "gemini"


def test_fastest_routing_uses_latency():
    PROVIDER_LATENCIES.clear()

    record_latency("gemini", 500)
    record_latency("groq", 200)

    assert select_provider("fastest") == "groq"


def test_invalid_policy():
    try:
        select_provider("invalid")
        assert False, "Expected ValueError"
    except ValueError:
        pass
