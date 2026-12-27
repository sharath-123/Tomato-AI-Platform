
import asyncio
import uuid
from time import time
from typing import Any

from services.gateway.app.providers.base import BaseProvider


class MockProviderError(Exception):
    def __init__(self, status_code: int, message: str):
        super().__init__(message)
        self.status_code = status_code
        self.code = f"mock_http_{status_code}"


class MockProvider(BaseProvider):
    def __init__(
        self,
        delay_ms: int = 100,
        error_status: int = 0,
    ):
        super().__init__(
            name="mock",
            client=None,
            model="tomato-mock-v1",
        )
        self.delay_ms = max(0, delay_ms)
        self.error_status = error_status

    async def chat_completion(
        self,
        messages: list[dict],
        **kwargs: Any,
    ) -> dict:

        await asyncio.sleep(self.delay_ms / 1000)

        if self.error_status in (429, 500):
            raise MockProviderError(
                self.error_status,
                "Simulated mock provider failure",
            )

        prompt = " ".join(
            str(message.get("content", ""))
            for message in messages
            if message.get("role") == "user"
        )

        content = (
            f"[MOCK RESPONSE] Successfully processed request: "
            f"{prompt[:300]}"
        )

        prompt_tokens = max(1, len(prompt.split()))
        completion_tokens = max(1, len(content.split()))

        return {
            "id": f"chatcmpl-mock-{uuid.uuid4()}",
            "object": "chat.completion",
            "created": int(time()),
            "model": self.model,
            "choices": [
                {
                    "index": 0,
                    "message": {
                        "role": "assistant",
                        "content": content,
                    },
                    "finish_reason": "stop",
                }
            ],
            "usage": {
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "total_tokens": prompt_tokens + completion_tokens,
            },
        }

    async def health_check(self) -> bool:
        return True

    async def stream_chat_completion(
        self,
        messages: list[dict],
        **kwargs: Any,
    ):
        response = await self.chat_completion(
            messages,
            **kwargs,
        )

        content = response["choices"][0]["message"]["content"]

        yield {
            "id": response["id"],
            "object": "chat.completion.chunk",
            "model": self.model,
            "choices": [
                {
                    "index": 0,
                    "delta": {"role": "assistant", "content": content},
                    "finish_reason": None,
                }
            ],
        }

        yield {
            "id": response["id"],
            "object": "chat.completion.chunk",
            "model": self.model,
            "choices": [
                {
                    "index": 0,
                    "delta": {},
                    "finish_reason": "stop",
                }
            ],
            "usage": response["usage"],
        }
