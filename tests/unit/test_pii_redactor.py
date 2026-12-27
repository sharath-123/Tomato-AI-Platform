
from services.gateway.app.middleware.pii_redactor import (
    redact_text,
    redact_messages,
)


def test_redacts_email():
    result = redact_text("Contact me at sharath@example.com")
    assert result == "Contact me at [REDACTED_EMAIL]"


def test_redacts_indian_phone_number():
    result = redact_text("Call me at 9876543210")
    assert result == "Call me at [REDACTED_PHONE]"


def test_redacts_phone_with_country_code():
    result = redact_text("Call me at +91 9876543210")
    assert result == "Call me at [REDACTED_PHONE]"


def test_redacts_aadhaar():
    result = redact_text("Aadhaar: 1234 5678 9012")
    assert result == "Aadhaar: [REDACTED_AADHAAR]"


def test_redacts_aadhaar_without_spaces():
    result = redact_text("Aadhaar: 123456789012")
    assert result == "Aadhaar: [REDACTED_AADHAAR]"


def test_redacts_pan():
    result = redact_text("PAN: ABCDE1234F")
    assert result == "PAN: [REDACTED_PAN]"


def test_redacts_multiple_pii_types():
    text = (
        "Email: user@example.com, "
        "Phone: 9876543210, "
        "PAN: ABCDE1234F"
    )

    result = redact_text(text)

    assert "[REDACTED_EMAIL]" in result
    assert "[REDACTED_PHONE]" in result
    assert "[REDACTED_PAN]" in result
    assert "user@example.com" not in result
    assert "9876543210" not in result
    assert "ABCDE1234F" not in result


def test_preserves_text_without_pii():
    text = "Please check the invoice status."
    assert redact_text(text) == text


def test_redacts_messages_without_mutating_original():
    messages = [
        {
            "role": "user",
            "content": "Email me at user@example.com",
        }
    ]

    result = redact_messages(messages)

    assert result[0]["content"] == (
        "Email me at [REDACTED_EMAIL]"
    )
    assert messages[0]["content"] == (
        "Email me at user@example.com"
    )


def test_redacts_text_parts_in_multimodal_content():
    messages = [
        {
            "role": "user",
            "content": [
                {"type": "text", "text": "My PAN is ABCDE1234F"},
                {"type": "image_url", "image_url": {"url": "https://example.com/image.png"}},
            ],
        }
    ]

    result = redact_messages(messages)

    assert result[0]["content"][0]["text"] == (
        "My PAN is [REDACTED_PAN]"
    )
    assert result[0]["content"][1] == messages[0]["content"][1]
