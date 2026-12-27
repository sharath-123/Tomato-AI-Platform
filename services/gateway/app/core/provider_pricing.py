
from decimal import Decimal

from services.gateway.app.core.config import settings


PROVIDER_PRICING = {
    "gemini": {
        "input": Decimal(
            str(settings.gemini_input_price_per_million_inr)
        ),
        "output": Decimal(
            str(settings.gemini_output_price_per_million_inr)
        ),
    },
    "groq": {
        "input": Decimal(
            str(settings.groq_input_price_per_million_inr)
        ),
        "output": Decimal(
            str(settings.groq_output_price_per_million_inr)
        ),
    },
}


def get_provider_pricing(provider_name: str) -> dict:
    pricing = PROVIDER_PRICING.get(provider_name)

    if pricing is None:
        raise ValueError(
            f"Pricing not configured for provider: {provider_name}"
        )

    if pricing["input"] <= 0 or pricing["output"] <= 0:
        raise ValueError(
            f"Invalid pricing configuration for provider: {provider_name}"
        )

    return pricing
