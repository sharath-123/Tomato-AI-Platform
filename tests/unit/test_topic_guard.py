
from services.gateway.app.middleware.topic_guard import (
    extract_user_text,
    find_blocked_topic,
)


def test_detects_blocked_topic():
    messages = [
        {"role": "user", "content": "Please perform competitor analysis"}
    ]

    assert find_blocked_topic(
        messages,
        ["competitor analysis"],
    ) == "competitor analysis"


def test_matching_is_case_insensitive():
    messages = [
        {"role": "user", "content": "I need COMPETITOR ANALYSIS"}
    ]

    assert find_blocked_topic(
        messages,
        ["competitor analysis"],
    ) == "competitor analysis"


def test_supports_flexible_whitespace():
    messages = [
        {"role": "user", "content": "I need competitor    analysis"}
    ]

    assert find_blocked_topic(
        messages,
        ["competitor analysis"],
    ) == "competitor analysis"


def test_does_not_match_partial_words():
    messages = [
        {"role": "user", "content": "I use NoSQL databases"}
    ]

    assert find_blocked_topic(
        messages,
        ["SQL"],
    ) is None


def test_allows_unblocked_topic():
    messages = [
        {"role": "user", "content": "Please explain Spring Boot"}
    ]

    assert find_blocked_topic(
        messages,
        ["competitor analysis", "financial advice"],
    ) is None


def test_empty_blocked_topics():
    messages = [
        {"role": "user", "content": "Hello"}
    ]

    assert find_blocked_topic(messages, []) is None


def test_ignores_non_user_messages():
    messages = [
        {"role": "system", "content": "competitor analysis"},
        {"role": "assistant", "content": "competitor analysis"},
    ]

    assert find_blocked_topic(
        messages,
        ["competitor analysis"],
    ) is None


def test_supports_multimodal_text_parts():
    messages = [
        {
            "role": "user",
            "content": [
                {"type": "text", "text": "Please discuss financial advice"},
                {"type": "image_url", "image_url": {"url": "https://example.com/image.png"}},
            ],
        }
    ]

    assert find_blocked_topic(
        messages,
        ["financial advice"],
    ) == "financial advice"


def test_extracts_user_text_only():
    messages = [
        {"role": "system", "content": "System instructions"},
        {"role": "user", "content": "Hello"},
        {"role": "assistant", "content": "Hi"},
    ]

    assert extract_user_text(messages) == "Hello"


def test_handles_empty_user_content():
    messages = [
        {"role": "user", "content": ""}
    ]

    assert find_blocked_topic(
        messages,
        ["financial advice"],
    ) is None
