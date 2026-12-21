
from abc import ABC, abstractmethod
from typing import Any


class BaseProvider(ABC):

    def __init__(self, name: str, client: Any, model: str):
        self.name = name
        self.client = client
        self.model = model

    @abstractmethod
    async def chat_completion(
        self,
        messages: list[dict],
        **kwargs
    ) -> dict:
        pass

    async def stream_chat_completion(
        self,
        messages: list[dict],
        **kwargs
    ):
        stream = await self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            stream=True,
            **kwargs,
        )

        async for chunk in stream:
            yield chunk.model_dump(exclude_none=True)

    @abstractmethod
    async def health_check(self) -> bool:
        pass
