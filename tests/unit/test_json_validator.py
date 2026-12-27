
import pytest

from services.gateway.app.middleware.json_validator import (
    JSONResponseValidationError,
    validate_json_response,
)


ORDER_SCHEMA = {
    "type": "object",
    "properties": {
        "status": {
            "type": "string",
            "enum": ["approved", "rejected"],
        },
        "amount": {
            "type": "number",
        },
    },
    "required": ["status", "amount"],
    "additionalProperties": False,
}


def test_accepts_valid_json_response():
    content = '{"status": "approved", "amount": 250}'

    result = validate_json_response(content, ORDER_SCHEMA)

    assert result == {
        "status": "approved",
        "amount": 250,
    }


def test_rejects_invalid_json():
    content = '{"status": "approved", "amount": }'

    with pytest.raises(
        JSONResponseValidationError,
        match="invalid JSON",
    ):
        validate_json_response(content, ORDER_SCHEMA)


def test_rejects_missing_required_field():
    content = '{"status": "approved"}'

    with pytest.raises(
        JSONResponseValidationError,
        match="validation failed",
    ):
        validate_json_response(content, ORDER_SCHEMA)


def test_rejects_wrong_field_type():
    content = '{"status": "approved", "amount": "250"}'

    with pytest.raises(
        JSONResponseValidationError,
        match="validation failed",
    ):
        validate_json_response(content, ORDER_SCHEMA)


def test_rejects_value_outside_enum():
    content = '{"status": "pending", "amount": 250}'

    with pytest.raises(
        JSONResponseValidationError,
        match="validation failed",
    ):
        validate_json_response(content, ORDER_SCHEMA)


def test_rejects_additional_properties():
    content = (
        '{"status": "approved", "amount": 250, '
        '"customer_secret": "sensitive"}'
    )

    with pytest.raises(
        JSONResponseValidationError,
        match="validation failed",
    ):
        validate_json_response(content, ORDER_SCHEMA)


def test_rejects_invalid_schema():
    invalid_schema = {
        "type": "not-a-valid-json-type",
    }

    with pytest.raises(
        JSONResponseValidationError,
        match="Schema is invalid",
    ):
        validate_json_response('{"status": "approved"}', invalid_schema)


def test_rejects_non_string_content():
    with pytest.raises(
        JSONResponseValidationError,
        match="must be a string",
    ):
        validate_json_response(
            {"status": "approved"},
            ORDER_SCHEMA,
        )


def test_accepts_zero_amount():
    content = '{"status": "approved", "amount": 0}'

    result = validate_json_response(content, ORDER_SCHEMA)

    assert result["amount"] == 0
