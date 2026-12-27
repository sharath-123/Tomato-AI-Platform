
from functools import lru_cache
from fastembed import TextEmbedding

MODEL_NAME = "BAAI/bge-small-en-v1.5"
EMBEDDING_DIMENSION = 384


@lru_cache(maxsize=1)
def get_embedding_model() -> TextEmbedding:
    """Load the embedding model once per process."""
    return TextEmbedding(model_name=MODEL_NAME)


def generate_embedding(text: str) -> list[float]:
    """Convert text into a normalized semantic embedding."""
    if not text or not text.strip():
        raise ValueError("Text cannot be empty")

    model = get_embedding_model()

    embeddings = list(model.embed([text.strip()]))

    if not embeddings:
        raise RuntimeError("Embedding generation returned no result")

    vector = embeddings[0].tolist()

    if len(vector) != EMBEDDING_DIMENSION:
        raise RuntimeError(
            f"Expected {EMBEDDING_DIMENSION} dimensions, "
            f"received {len(vector)}"
        )

    return vector
