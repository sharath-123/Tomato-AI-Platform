
from decimal import Decimal

import pytest

from services.gateway.app.core.provider_pricing import (
    get_provider_pricing,
)


def test_gemini_pricing_is_available():
    pricing = get_provider_pricing("gemini")

    assert pricing["input"] > Decimal("0")
    assert pricing["output"] > Decimal("0")


def test_groq_pricing_is_available():
    pricing = get_provider_pricing("groq")

    assert pricing["input"] > Decimal("0")
    assert pricing["output"] > Decimal("0")


def test_unknown_provider_pricing_is_rejected():
    with pytest.raises(ValueError, match="Pricing not configured"):
        get_provider_pricing("unknown")


def test_invalid_provider_pricing_is_rejected(monkeypatch):
    from services.gateway.app.core import provider_pricing

    monkeypatch.setitem(
        provider_pricing.PROVIDER_PRICING,
        "gemini",
        {
            "input": Decimal("0"),
            "output": Decimal("10"),
        },
    )

    with pytest.raises(ValueError, match="Invalid pricing"):
        get_provider_pricing("gemini")
