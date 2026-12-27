
import json
from typing import Any

from jsonschema import Draft202012Validator


class JSONResponseValidationError(ValueError):
    """Raised when model output is invalid JSON or violates its schema."""

    pass


def validate_json_response(
    content: str,
    schema: dict[str, Any],
) -> Any:
    """
    Parse model output as JSON and validate it against a JSON Schema.

    Returns the parsed JSON value when valid.
    Raises JSONResponseValidationError when parsing or validation fails.
    """
    if not isinstance(content, str):
        raise JSONResponseValidationError(
            "Model response content must be a string"
        )

    if not isinstance(schema, dict):
        raise JSONResponseValidationError(
            "JSON Schema must be an object"
        )

    try:
        parsed = json.loads(content)
    except json.JSONDecodeError as exc:
        raise JSONResponseValidationError(
            "Model returned invalid JSON"
        ) from exc

    try:
        Draft202012Validator.check_schema(schema)
    except Exception as exc:
        raise JSONResponseValidationError(
            "The supplied JSON Schema is invalid"
        ) from exc

    validator = Draft202012Validator(schema)
    errors = sorted(
        validator.iter_errors(parsed),
        key=lambda error: list(error.absolute_path),
    )

    if errors:
        # Return a concise validation message without including
        # the original model response or potentially sensitive values.
        messages = [
            f"{list(error.absolute_path)}: {error.message}"
            for error in errors[:5]
        ]

        raise JSONResponseValidationError(
            "JSON Schema validation failed: " + "; ".join(messages)
        )

    return parsed
