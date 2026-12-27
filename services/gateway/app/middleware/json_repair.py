
import json
from typing import Any

from services.gateway.app.middleware.json_validator import (
    JSONResponseValidationError,
    validate_json_response,
)
from services.gateway.app.middleware.pii_redactor import redact_text


class JSONRepairError(JSONResponseValidationError):
    """Repair failure that preserves provider usage for billing."""

    def __init__(
        self,
        message: str,
        response: dict[str, Any] | None = None,
        usage: dict[str, int] | None = None,
        usage_complete: bool = False,
    ):
        super().__init__(message)
        self.response = response
        self.usage = usage or {
            "prompt_tokens": 0,
            "completion_tokens": 0,
        }
        self.usage_complete = usage_complete


def extract_assistant_content(response: dict[str, Any]) -> str:
    try:
        content = response["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        raise JSONResponseValidationError(
            "Provider response does not contain assistant content"
        )

    if isinstance(content, str):
        return content

    if isinstance(content, list):
        text_parts = [
            part["text"]
            for part in content
            if isinstance(part, dict)
            and part.get("type") == "text"
            and isinstance(part.get("text"), str)
        ]

        if text_parts:
            return "\n".join(text_parts)

    raise JSONResponseValidationError(
        "Provider returned unsupported assistant content"
    )


def extract_usage(
    response: dict[str, Any],
) -> dict[str, int] | None:
    usage = response.get("usage") or {}

    prompt_tokens = usage.get("prompt_tokens")
    completion_tokens = usage.get("completion_tokens")

    if (
        isinstance(prompt_tokens, bool)
        or isinstance(completion_tokens, bool)
        or not isinstance(prompt_tokens, int)
        or not isinstance(completion_tokens, int)
        or prompt_tokens < 0
        or completion_tokens < 0
    ):
        return None

    return {
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
    }


def combine_usage(
    first: dict[str, int],
    second: dict[str, int],
) -> dict[str, int]:
    return {
        "prompt_tokens": (
            first["prompt_tokens"] + second["prompt_tokens"]
        ),
        "completion_tokens": (
            first["completion_tokens"] + second["completion_tokens"]
        ),
    }


async def validate_and_repair_response(
    provider: Any,
    messages: list[dict[str, Any]],
    response: dict[str, Any],
    schema: dict[str, Any],
    generation_options: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any], bool]:

    original_usage = extract_usage(response)

    # First attempt: validate the original provider response.
    try:
        original_content = extract_assistant_content(response)
        parsed = validate_json_response(original_content, schema)

        # Preserve the original response object when no repair is needed.
        return response, parsed, False

    except JSONResponseValidationError:
        pass

    # Second attempt: request one repair from the same provider.
    try:
        original_content = extract_assistant_content(response)

        repair_messages = [
            *messages,
            {
                "role": "assistant",
                "content": redact_text(original_content),
            },
            {
                "role": "user",
                "content": (
                    "Your previous response did not satisfy the required "
                    "JSON Schema. Correct it and return only valid JSON. "
                    "Do not include Markdown fences or explanations.\n\n"
                    "Required JSON Schema:\n"
                    f"{json.dumps(schema, ensure_ascii=False)}"
                ),
            },
        ]

        repair_options = {
            key: value
            for key, value in generation_options.items()
            if key != "response_format"
        }

        repair_response = await provider.chat_completion(
            messages=repair_messages,
            **repair_options,
        )

    except Exception as exc:
        raise JSONRepairError(
            "JSON repair provider call failed",
            response=response,
            usage=original_usage,
            usage_complete=False,
        ) from exc

    # Calculate combined usage only when both calls provide valid usage.
    repair_usage = extract_usage(repair_response)

    usage_complete = (
        original_usage is not None
        and repair_usage is not None
    )

    if usage_complete:
        total_usage = combine_usage(
            original_usage,
            repair_usage,
        )
    else:
        total_usage = {
            "prompt_tokens": 0,
            "completion_tokens": 0,
        }

    # Validate the repaired response. Never attempt another repair.
    try:
        repaired_content = extract_assistant_content(repair_response)

        parsed = validate_json_response(
            repaired_content,
            schema,
        )

    except JSONResponseValidationError as exc:
        raise JSONRepairError(
            "JSON response remained invalid after one repair attempt",
            response=repair_response,
            usage=total_usage,
            usage_complete=usage_complete,
        ) from exc

    # Prepare the successful repaired response.
    final_response = dict(repair_response)

    final_response["usage"] = {
        **(repair_response.get("usage") or {}),
        "prompt_tokens": total_usage["prompt_tokens"],
        "completion_tokens": total_usage["completion_tokens"],
        "total_tokens": (
            total_usage["prompt_tokens"]
            + total_usage["completion_tokens"]
        ),
    }

    # Internal gateway billing signal. Remove before returning to clients.
    final_response["_tomato_usage_complete"] = usage_complete

    return final_response, parsed, True
