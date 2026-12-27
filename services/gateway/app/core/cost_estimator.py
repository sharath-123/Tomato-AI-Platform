
from decimal import Decimal, ROUND_CEILING

from services.gateway.app.core.cost_calculator import calculate_cost_inr
from services.gateway.app.core.provider_pricing import get_provider_pricing


def estimate_request_cost(
    provider_name: str,
    messages: list[dict],
    max_tokens: int,
) -> Decimal:
    """
    Estimate request cost before provider execution.

    Uses a conservative character-based input estimate.
    This is a reservation estimate, not actual billing usage.
    """

    if max_tokens < 1:
        raise ValueError("max_tokens must be positive")

    pricing = get_provider_pricing(provider_name)

    content = " ".join(
        str(message.get("content", ""))
        for message in messages
    )

    # Conservative approximation: one estimated token per character.
    estimated_input_tokens = max(1, len(content))

    estimated_cost = calculate_cost_inr(
        prompt_tokens=estimated_input_tokens,
        completion_tokens=max_tokens,
        input_price_per_million=pricing["input"],
        output_price_per_million=pricing["output"],
    )

    # Add 25% reservation headroom.
    return (
        estimated_cost * Decimal("1.25")
    ).quantize(
        Decimal("0.000001"),
        rounding=ROUND_CEILING,
    )
