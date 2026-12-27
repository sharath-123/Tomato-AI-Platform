
from services.gateway.app.core.config import settings
from services.gateway.app.providers.gemini import GeminiProvider
from services.gateway.app.providers.groq import GroqProvider
from services.gateway.app.providers.mock import MockProvider


def build_provider_registry():
    providers = {}

    if settings.gemini_api_key and settings.gemini_model:
        providers["gemini"] = GeminiProvider()

    if settings.groq_api_key and settings.groq_model:
        providers["groq"] = GroqProvider()

    return providers


provider_registry = build_provider_registry()

_mock_provider = None


def get_provider(name: str):
    return provider_registry.get(name)


def get_provider_names() -> list[str]:
    """Return only real providers for normal routing and fallback."""
    return list(provider_registry.keys())


def get_mock_provider():
    """Return the isolated mock provider when explicitly enabled."""
    global _mock_provider

    if not settings.mock_provider_enabled:
        return None

    if _mock_provider is None:
        _mock_provider = MockProvider(
            delay_ms=settings.mock_provider_delay_ms,
            error_status=settings.mock_provider_error_status,
        )

    return _mock_provider
