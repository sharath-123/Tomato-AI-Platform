
import re
from typing import Any


# Aadhaar is checked before phone numbers to avoid partial phone matches.
PII_PATTERNS = [
    (
        "AADHAAR",
        re.compile(r"(?<!\d)\d{4}[\s-]?\d{4}[\s-]?\d{4}(?!\d)"),
    ),
    (
        "EMAIL",
        re.compile(
            r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b",
            re.IGNORECASE,
        ),
    ),
    (
        "PAN",
        re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b", re.IGNORECASE),
    ),
    (
        "PHONE",
        re.compile(
            r"(?<!\d)(?:\+91[\s-]?|91[\s-]?)?[6-9]\d{9}(?!\d)"
        ),
    ),
]


def redact_text(text: str) -> str:
    """Redact supported PII from a text string."""
    if not isinstance(text, str):
        return text

    redacted = text

    for pii_type, pattern in PII_PATTERNS:
        redacted = pattern.sub(
            f"[REDACTED_{pii_type}]",
            redacted,
        )

    return redacted


def redact_messages(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """
    Return a redacted copy of chat messages.

    Supports normal string content and text parts in
    OpenAI-style multimodal content arrays.
    Does not mutate the caller's original messages.
    """
    redacted_messages = []

    for message in messages:
        safe_message = dict(message)
        content = safe_message.get("content")

        if isinstance(content, str):
            safe_message["content"] = redact_text(content)

        elif isinstance(content, list):
            safe_parts = []

            for part in content:
                if isinstance(part, dict):
                    safe_part = dict(part)

                    if (
                        safe_part.get("type") == "text"
                        and isinstance(safe_part.get("text"), str)
                    ):
                        safe_part["text"] = redact_text(
                            safe_part["text"]
                        )

                    safe_parts.append(safe_part)
                else:
                    safe_parts.append(part)

            safe_message["content"] = safe_parts

        redacted_messages.append(safe_message)

    return redacted_messages
