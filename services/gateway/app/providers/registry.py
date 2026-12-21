
from services.gateway.app.core.config import settings
from services.gateway.app.providers.gemini import GeminiProvider
from services.gateway.app.providers.groq import GroqProvider


def build_provider_registry():

    providers = {}

    if settings.gemini_api_key and settings.gemini_model:
        providers["gemini"] = GeminiProvider()

    if settings.groq_api_key and settings.groq_model:
        providers["groq"] = GroqProvider()

    return providers


provider_registry = build_provider_registry()


def get_provider(name: str):
    return provider_registry.get(name)


def get_provider_names() -> list[str]:
    return list(provider_registry.keys())
