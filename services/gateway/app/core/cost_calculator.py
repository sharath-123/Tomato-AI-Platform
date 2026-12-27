
from decimal import Decimal, ROUND_HALF_UP


def calculate_cost_inr(
    prompt_tokens: int,
    completion_tokens: int,
    input_price_per_million: Decimal,
    output_price_per_million: Decimal,
) -> Decimal:
    """
    Calculate LLM request cost in INR.

    Prices are INR per 1 million tokens.
    """

    if prompt_tokens < 0 or completion_tokens < 0:
        raise ValueError("Token counts cannot be negative")

    if input_price_per_million < 0 or output_price_per_million < 0:
        raise ValueError("Token prices cannot be negative")

    if input_price_per_million == 0 or output_price_per_million == 0:
        raise ValueError("Provider token pricing must be configured")

    input_cost = (
        Decimal(prompt_tokens)
        * input_price_per_million
        / Decimal("1000000")
    )

    output_cost = (
        Decimal(completion_tokens)
        * output_price_per_million
        / Decimal("1000000")
    )

    total_cost = input_cost + output_cost

    return total_cost.quantize(
        Decimal("0.000001"),
        rounding=ROUND_HALF_UP,
    )
