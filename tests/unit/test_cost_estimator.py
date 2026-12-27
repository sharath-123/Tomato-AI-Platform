
from decimal import Decimal

import pytest

from services.gateway.app.core.cost_estimator import estimate_request_cost


def test_estimates_positive_request_cost():
    cost = estimate_request_cost(
        provider_name="gemini",
        messages=[
            {"role": "user", "content": "Hello Tomato"}
        ],
        max_tokens=100,
    )

    assert cost > Decimal("0")


def test_estimate_increases_with_output_limit():
    small = estimate_request_cost(
        "gemini",
        [{"role": "user", "content": "Hello"}],
        50,
    )

    large = estimate_request_cost(
        "gemini",
        [{"role": "user", "content": "Hello"}],
        500,
    )

    assert large > small


def test_estimate_increases_with_input_length():
    short = estimate_request_cost(
        "gemini",
        [{"role": "user", "content": "Hi"}],
        100,
    )

    long = estimate_request_cost(
        "gemini",
        [{"role": "user", "content": "Hello " * 100}],
        100,
    )

    assert long > short


def test_rejects_invalid_output_limit():
    with pytest.raises(ValueError, match="max_tokens must be positive"):
        estimate_request_cost(
            "gemini",
            [{"role": "user", "content": "Hello"}],
            0,
        )
