
from openai import AsyncOpenAI

from services.gateway.app.core.config import settings
from services.gateway.app.providers.base import BaseProvider


class GroqProvider(BaseProvider):

    def __init__(self):
        client = AsyncOpenAI(
            api_key=settings.groq_api_key,
            base_url=settings.groq_base_url,
            timeout=30.0,
            max_retries=0,
        )

        super().__init__(
            name="groq",
            client=client,
            model=settings.groq_model,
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
