
from decimal import Decimal

import pytest

from services.gateway.app.core.cost_calculator import calculate_cost_inr


def test_calculates_input_and_output_cost():
    cost = calculate_cost_inr(
        prompt_tokens=1000,
        completion_tokens=500,
        input_price_per_million=Decimal("100"),
        output_price_per_million=Decimal("200"),
    )

    assert cost == Decimal("0.200000")


def test_calculates_zero_cost_for_zero_tokens():
    cost = calculate_cost_inr(
        prompt_tokens=0,
        completion_tokens=0,
        input_price_per_million=Decimal("100"),
        output_price_per_million=Decimal("200"),
    )

    assert cost == Decimal("0.000000")


@pytest.mark.parametrize(
    "prompt_tokens, completion_tokens",
    [
        (-1, 100),
        (100, -1),
    ],
)
def test_rejects_negative_token_counts(prompt_tokens, completion_tokens):
    with pytest.raises(ValueError, match="Token counts cannot be negative"):
        calculate_cost_inr(
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            input_price_per_million=Decimal("100"),
            output_price_per_million=Decimal("200"),
        )


def test_rejects_missing_pricing():
    with pytest.raises(ValueError, match="Provider token pricing must be configured"):
        calculate_cost_inr(
            prompt_tokens=100,
            completion_tokens=50,
            input_price_per_million=Decimal("0"),
            output_price_per_million=Decimal("200"),
        )


def test_rejects_negative_pricing():
    with pytest.raises(ValueError, match="Token prices cannot be negative"):
        calculate_cost_inr(
            prompt_tokens=100,
            completion_tokens=50,
            input_price_per_million=Decimal("-10"),
            output_price_per_million=Decimal("200"),
        )
