
import re
from typing import Any


def extract_user_text(messages: list[dict[str, Any]]) -> str:
    """Extract text from user messages only."""
    parts = []

    for message in messages:
        if message.get("role") != "user":
            continue

        content = message.get("content")

        if isinstance(content, str):
            parts.append(content)

        elif isinstance(content, list):
            for part in content:
                if (
                    isinstance(part, dict)
                    and part.get("type") == "text"
                    and isinstance(part.get("text"), str)
                ):
                    parts.append(part["text"])

    return " ".join(parts)


def find_blocked_topic(
    messages: list[dict[str, Any]],
    blocked_topics: list[str] | None,
) -> str | None:
    """
    Return the configured blocked phrase if it appears
    as a whole phrase in user-provided text.
    Matching is case-insensitive.
    """
    if not blocked_topics:
        return None

    user_text = extract_user_text(messages)

    if not user_text:
        return None

    for topic in blocked_topics:
        if not isinstance(topic, str):
            continue

        topic = topic.strip()

        if not topic:
            continue

        # Allow flexible whitespace between words.
        escaped_topic = re.escape(topic)
        escaped_topic = escaped_topic.replace(r"\ ", r"\s+")

        pattern = re.compile(
            rf"(?<!\w){escaped_topic}(?!\w)",
            re.IGNORECASE,
        )

        if pattern.search(user_text):
            return topic

    return None
