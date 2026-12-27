import asyncio
import json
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
                SimpleNamespace(
                    id="api-key-id",
                    team_id="test-team",
                )
            )

        return FakeResult(
            SimpleNamespace(
                id="test-team",
                rpm_limit=60,
                routing_policy="quality",
                budget_inr=100,
                blocked_topics=[],
            )
        )


class FakeProvider:
    def __init__(self, chunks=None, fail=False):
        self.chunks = chunks or []
        self.fail = fail

    async def stream_chat_completion(self, messages, **kwargs):
        for chunk in self.chunks:
            yield chunk

        if self.fail:
            raise RuntimeError("Simulated provider failure")


@pytest.fixture
def setup_streaming(monkeypatch):
    provider = FakeProvider()

    team = SimpleNamespace(
        id="test-team",
        rpm_limit=60,
        routing_policy="quality",
        # blocked_topics = [],
    )

    monkeypatch.setattr(
        chat,
        "hash_api_key",
        lambda key: "hashed-test-key",
    )

    monkeypatch.setattr(
        chat,
        "check_rate_limit",
        lambda **kwargs: _allowed_rate_limit(),
    )

    monkeypatch.setattr(
        chat,
        "get_provider_names",
        lambda: ["gemini", "groq"],
    )

    monkeypatch.setattr(
        chat,
        "get_provider",
        lambda name: provider,
    )

    monkeypatch.setattr(
        chat,
        "estimate_request_cost",
        lambda provider_name, messages, max_tokens: Decimal("0.02"),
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
        "record_latency",
        lambda *args: None,
    )

    reservations = []
    settlements = []

    async def fake_reserve(team_id, amount_inr):
        reservations.append((team_id, amount_inr))
        return "test-reservation"

    async def fake_settle(reservation_id, actual_cost_inr):
        settlements.append((reservation_id, actual_cost_inr))
        return Decimal("0.01")

    async def fake_release(reservation_id):
        return None

    monkeypatch.setattr(chat, "reserve_budget", fake_reserve)
    monkeypatch.setattr(chat, "settle_budget", fake_settle)
    monkeypatch.setattr(chat, "release_budget", fake_release)

    return SimpleNamespace(
        provider=provider,
        reservations=reservations,
        settlements=settlements,
    )


async def _allowed_rate_limit():
    return {
        "allowed": True,
        "limit": 60,
        "used": 1,
        "remaining": 59,
        "retry_after_seconds": 0,
    }



async def create_stream_response():
    return await chat.chat_completions(
        payload={
            "model": "gemini",
            "messages": [
                {"role": "user", "content": "Hello"}
            ],
            "stream": True,
            "max_tokens": 100,
        },
        credentials=HTTPAuthorizationCredentials(
            scheme="Bearer",
            credentials="test-api-key",
        ),
        db=FakeDB(),
        x_tomato_chaos=None,
    )



async def collect_stream(response):
    events = []

    async for item in response.body_iterator:
        if isinstance(item, bytes):
            item = item.decode()

        events.append(item)

    return events


@pytest.mark.asyncio
async def test_successful_stream_bills_actual_usage(
    setup_streaming,
):
    setup_streaming.provider.chunks = [
        {
            "choices": [
                {
                    "delta": {"content": "Hello"},
                    "index": 0,
                }
            ]
        },
        {
            "choices": [],
            "usage": {
                "prompt_tokens": 100,
                "completion_tokens": 50,
                "total_tokens": 150,
            },
        },
    ]

    response = await create_stream_response()
    events = await collect_stream(response)

    assert response.status_code == 200
    assert len(setup_streaming.reservations) == 1
    assert len(setup_streaming.settlements) == 1

    reservation_id, actual_cost = (
        setup_streaming.settlements[0]
    )

    assert reservation_id == "test-reservation"
    assert actual_cost == Decimal("0.02")

    assert any("[DONE]" in event for event in events)


@pytest.mark.asyncio
async def test_missing_usage_uses_estimated_cost(
    setup_streaming,
):
    setup_streaming.provider.chunks = [
        {
            "choices": [
                {
                    "delta": {"content": "Hello"},
                    "index": 0,
                }
            ]
        }
    ]

    response = await create_stream_response()
    await collect_stream(response)

    assert len(setup_streaming.settlements) == 1

    _, actual_cost = setup_streaming.settlements[0]

    assert actual_cost == Decimal("0.02")


@pytest.mark.asyncio
async def test_provider_failure_uses_estimated_cost(
    setup_streaming,
):
    setup_streaming.provider.chunks = [
        {
            "choices": [
                {
                    "delta": {"content": "Partial"},
                    "index": 0,
                }
            ]
        }
    ]

    setup_streaming.provider.fail = True

    response = await create_stream_response()
    events = await collect_stream(response)

    assert any(
        "provider_error" in event
        for event in events
    )

    assert len(setup_streaming.settlements) == 1

    _, actual_cost = setup_streaming.settlements[0]

    assert actual_cost == Decimal("0.02")


@pytest.mark.asyncio
async def test_settlement_failure_does_not_crash_stream(
    setup_streaming,
    monkeypatch,
):
    async def failed_settlement(
        reservation_id,
        actual_cost_inr,
    ):
        raise RuntimeError("Database unavailable")

    monkeypatch.setattr(
        chat,
        "settle_budget",
        failed_settlement,
    )

    setup_streaming.provider.chunks = [
        {
            "choices": [
                {
                    "delta": {"content": "Hello"},
                    "index": 0,
                }
            ]
        }
    ]

    response = await create_stream_response()
    events = await collect_stream(response)

    assert response.status_code == 200
    assert any("[DONE]" in event for event in events)
