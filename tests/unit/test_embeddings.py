
from services.gateway.app.cache.embeddings import (
    EMBEDDING_DIMENSION,
    generate_embedding,
)


def test_embedding_has_expected_dimensions():
    vector = generate_embedding(
        "What is the refund status of my order?"
    )

    assert len(vector) == EMBEDDING_DIMENSION


def test_embedding_values_are_finite():
    vector = generate_embedding("Hello Tomato AI")

    assert all(
        isinstance(value, float) and value == value
        for value in vector
    )


def test_empty_text_is_rejected():
    import pytest

    with pytest.raises(ValueError):
        generate_embedding("   ")
