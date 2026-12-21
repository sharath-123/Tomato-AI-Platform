
from openai import AsyncOpenAI

from services.gateway.app.core.config import settings
from services.gateway.app.providers.base import BaseProvider


class GeminiProvider(BaseProvider):

    def __init__(self):
        client = AsyncOpenAI(
            api_key=settings.gemini_api_key,
            base_url=settings.gemini_base_url,
            timeout=30.0,
            max_retries=0,
        )

        super().__init__(
            name="gemini",
            client=client,
            model=settings.gemini_model,
        )

    async def chat_completion(
        self,
        messages: list[dict],
        **kwargs,
    ) -> dict:

        response = await self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            **kwargs,
        )

        return response.model_dump()

    async def health_check(self) -> bool:
        try:
            await self.chat_completion(
                messages=[
                    {"role": "user", "content": "Reply with OK"}
                ],
                max_tokens=10,
            )
            return True
        except Exception:
            return False
