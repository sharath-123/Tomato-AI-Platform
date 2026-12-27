
from decimal import Decimal
from types import SimpleNamespace

import pytest
from fastapi.security import HTTPAuthorizationCredentials

from services.gateway.app.api import chat


class FakeResult:
    def __init__(self, value):
        self.value = value

    def scalar_one_or_none(self):
        return self.value


class FakeDB:
    def __init__(self):
        self.call_count = 0

    async def execute(self, query):
        self.call_count += 1

        if self.call_count == 1:
            return FakeResult(
                SimpleNamespace(team_id="test-team")
            )

        return FakeResult(
            SimpleNamespace(
                id="test-team",
                rpm_limit=60,
                routing_policy="quality",
                blocked_topics=[],
            )
        )


@pytest.mark.asyncio
async def test_gateway_sends_redacted_messages_to_provider(monkeypatch):
    original_messages = [
        {
            "role": "user",
            "content": (
                "My email is user@example.com, "
                "phone is 9876543210, "
                "and PAN is ABCDE1234F. "
                "Please help me."
            ),
        }
    ]

    received_by_provider = {}

    async def fake_execute_with_fallback(
        messages,
        preferred_provider,
        generation_options,
        chaos_provider=None,
    ):
        received_by_provider["messages"] = messages

        return (
            {
                "id": "test-completion",
                "object": "chat.completion",
                "choices": [],
                "usage": {
                    "prompt_tokens": 100,
                    "completion_tokens": 20,
                },
            },
            "gemini",
        )

    async def fake_rate_limit(**kwargs):
        return {
            "allowed": True,
            "limit": 60,
            "used": 1,
            "remaining": 59,
            "retry_after_seconds": 0,
        }

    async def fake_reserve_budget(**kwargs):
        return "test-reservation"

    async def fake_settle_budget(**kwargs):
        return Decimal("0.01")

    monkeypatch.setattr(
        chat,
        "hash_api_key",
        lambda key: "test-key-hash",
    )
    monkeypatch.setattr(
        chat,
        "check_rate_limit",
        fake_rate_limit,
    )
    monkeypatch.setattr(
        chat,
        "get_provider_names",
        lambda: ["gemini", "groq"],
    )
    monkeypatch.setattr(
        chat,
        "select_provider",
        lambda policy: "gemini",
    )
    monkeypatch.setattr(
        chat,
        "get_provider",
        lambda name: SimpleNamespace(model="test-model"),
    )
    monkeypatch.setattr(
        chat,
        "estimate_request_cost",
        lambda **kwargs: Decimal("0.02"),
    )
    monkeypatch.setattr(
        chat,
        "reserve_budget",
        fake_reserve_budget,
    )
    monkeypatch.setattr(
        chat,
        "settle_budget",
        fake_settle_budget,
    )
    monkeypatch.setattr(
        chat,
        "get_provider_pricing",
        lambda name: {
            "input": Decimal("100"),
            "output": Decimal("200"),
        },
    )
    monkeypatch.setattr(
        chat,
        "execute_with_fallback",
        fake_execute_with_fallback,
    )

    response = await chat.chat_completions(
        payload={
            "model": "auto",
            "messages": original_messages,
            "max_tokens": 100,
        },
        credentials=HTTPAuthorizationCredentials(
            scheme="Bearer",
            credentials="test-api-key",
        ),
        db=FakeDB(),
        x_tomato_chaos=None,
    )

    assert response.status_code == 200

    provider_content = received_by_provider["messages"][0]["content"]

    assert "[REDACTED_EMAIL]" in provider_content
    assert "[REDACTED_PHONE]" in provider_content
    assert "[REDACTED_PAN]" in provider_content

    assert "user@example.com" not in provider_content
    assert "9876543210" not in provider_content
    assert "ABCDE1234F" not in provider_content

    # The caller's original payload must remain unchanged.
    assert original_messages[0]["content"] == (
        "My email is user@example.com, "
        "phone is 9876543210, "
        "and PAN is ABCDE1234F. "
        "Please help me."
    )
