
import pytest

from services.gateway.app.middleware.json_repair import (
    JSONRepairError,
    validate_and_repair_response,
)


SCHEMA = {
    "type": "object",
    "properties": {
        "status": {
            "type": "string",
            "enum": ["approved", "rejected"],
        },
        "amount": {"type": "number"},
    },
    "required": ["status", "amount"],
    "additionalProperties": False,
}


def make_response(content, prompt_tokens=10, completion_tokens=5):
    return {
        "choices": [
            {
                "message": {
                    "role": "assistant",
                    "content": content,
                }
            }
        ],
        "usage": {
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": prompt_tokens + completion_tokens,
        },
    }


class FakeProvider:
    def __init__(self, responses=None, error=None):
        self.responses = list(responses or [])
        self.error = error
        self.calls = []

    async def chat_completion(self, messages, **kwargs):
        self.calls.append({
            "messages": messages,
            "kwargs": kwargs,
        })

        if self.error:
            raise self.error

        return self.responses.pop(0)


@pytest.mark.asyncio
async def test_valid_initial_response_does_not_repair():
    provider = FakeProvider()

    response = make_response(
        '{"status": "approved", "amount": 250}'
    )

    final_response, parsed, repair_used = (
        await validate_and_repair_response(
            provider=provider,
            messages=[
                {"role": "user", "content": "Return an order"}
            ],
            response=response,
            schema=SCHEMA,
            generation_options={},
        )
    )

    assert parsed == {
        "status": "approved",
        "amount": 250,
    }
    assert final_response is response
    assert repair_used is False
    assert len(provider.calls) == 0


@pytest.mark.asyncio
async def test_invalid_response_is_repaired_once():
    provider = FakeProvider(
        responses=[
            make_response(
                '{"status": "approved", "amount": 250}',
                prompt_tokens=20,
                completion_tokens=10,
            )
        ]
    )

    original = make_response(
        '{"status": "pending", "amount": "wrong"}',
        prompt_tokens=10,
        completion_tokens=5,
    )

    final_response, parsed, repair_used = (
        await validate_and_repair_response(
            provider=provider,
            messages=[
                {"role": "user", "content": "Return an order"}
            ],
            response=original,
            schema=SCHEMA,
            generation_options={"temperature": 0},
        )
    )

    assert parsed == {
        "status": "approved",
        "amount": 250,
    }
    assert repair_used is True
    assert len(provider.calls) == 1

    assert final_response["usage"]["prompt_tokens"] == 30
    assert final_response["usage"]["completion_tokens"] == 15
    assert final_response["usage"]["total_tokens"] == 45

    assert final_response["_tomato_usage_complete"] is True


@pytest.mark.asyncio
async def test_invalid_repair_is_not_retried():
    provider = FakeProvider(
        responses=[
            make_response(
                '{"status": "pending", "amount": "wrong"}',
                prompt_tokens=20,
                completion_tokens=10,
            )
        ]
    )

    original = make_response(
        '{"status": "pending", "amount": "wrong"}',
        prompt_tokens=10,
        completion_tokens=5,
    )

    with pytest.raises(
        JSONRepairError,
        match="remained invalid",
    ) as error:
        await validate_and_repair_response(
            provider=provider,
            messages=[
                {"role": "user", "content": "Return an order"}
            ],
            response=original,
            schema=SCHEMA,
            generation_options={},
        )

    assert len(provider.calls) == 1

    assert error.value.usage == {
        "prompt_tokens": 30,
        "completion_tokens": 15,
    }
    assert error.value.usage_complete is True


@pytest.mark.asyncio
async def test_repair_provider_failure_preserves_original_usage():
    provider = FakeProvider(
        error=RuntimeError("Provider unavailable")
    )

    original = make_response(
        '{"status": "pending"}',
        prompt_tokens=12,
        completion_tokens=7,
    )

    with pytest.raises(
        JSONRepairError,
        match="provider call failed",
    ) as error:
        await validate_and_repair_response(
            provider=provider,
            messages=[
                {"role": "user", "content": "Return an order"}
            ],
            response=original,
            schema=SCHEMA,
            generation_options={},
        )

    assert len(provider.calls) == 1

    assert error.value.usage == {
        "prompt_tokens": 12,
        "completion_tokens": 7,
    }

    # Original usage is known, but repair-attempt usage is unknown.
    assert error.value.usage_complete is False


@pytest.mark.asyncio
async def test_repair_does_not_repeat_response_format():
    provider = FakeProvider(
        responses=[
            make_response(
                '{"status": "approved", "amount": 250}'
            )
        ]
    )

    original = make_response(
        '{"status": "pending"}'
    )

    await validate_and_repair_response(
        provider=provider,
        messages=[
            {"role": "user", "content": "Return an order"}
        ],
        response=original,
        schema=SCHEMA,
        generation_options={
            "temperature": 0,
            "response_format": {"type": "json_object"},
        },
    )

    assert len(provider.calls) == 1
    assert provider.calls[0]["kwargs"] == {
        "temperature": 0,
    }


@pytest.mark.asyncio
async def test_missing_usage_marks_repair_billing_incomplete():
    provider = FakeProvider(
        responses=[
            {
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": (
                                '{"status": "approved", "amount": 250}'
                            ),
                        }
                    }
                ]
            }
        ]
    )

    original = make_response(
        '{"status": "pending"}',
        prompt_tokens=10,
        completion_tokens=5,
    )

    final_response, parsed, repair_used = (
        await validate_and_repair_response(
            provider=provider,
            messages=[
                {"role": "user", "content": "Return an order"}
            ],
            response=original,
            schema=SCHEMA,
            generation_options={},
        )
    )

    assert parsed == {
        "status": "approved",
        "amount": 250,
    }
    assert repair_used is True
    assert final_response["_tomato_usage_complete"] is False

    assert final_response["usage"]["prompt_tokens"] == 0
    assert final_response["usage"]["completion_tokens"] == 0
