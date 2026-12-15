
import math
from threading import Lock

from rag.config import (
    EMBEDDING_MODEL,
    EMBEDDING_LOCAL_ONLY,
    VECTOR_SIZE
)


class EmbeddingError(RuntimeError):
    """Base exception for embedding operations."""


class EmbeddingModelError(EmbeddingError):
    """Raised when the embedding model cannot be loaded."""


class EmbeddingGenerationError(EmbeddingError):
    """Raised when embedding generation fails."""


# Lazy model initialization.

_model = None

_model_lock = Lock()
_encode_lock = Lock()


def is_model_loaded():
    """Return whether the embedding model is loaded."""

    with _model_lock:
        return _model is not None


def get_embedding_model():
    """Load the embedding model once per process."""

    global _model

    with _model_lock:

        if _model is not None:
            return _model

        try:
            from sentence_transformers import (
                SentenceTransformer
            )

            candidate = SentenceTransformer(
                EMBEDDING_MODEL,
                local_files_only=EMBEDDING_LOCAL_ONLY
            )

            get_dimension = getattr(
                candidate,
                "get_embedding_dimension",
                None
            )

            if callable(get_dimension):
                dimension = get_dimension()
            else:
                dimension = (
                    candidate.get_sentence_embedding_dimension()
                )

            if dimension != VECTOR_SIZE:
                raise ValueError(
                    "Incompatible embedding dimension: "
                    f"expected {VECTOR_SIZE}, "
                    f"received {dimension}"
                )

        except Exception as exc:

            raise EmbeddingModelError(
                "Unable to load the embedding model"
            ) from exc

        _model = candidate

        return _model


def generate_embeddings(texts, is_query=False):
    """Generate normalized multilingual E5 embeddings."""

    # Validate input parameters.

    if not isinstance(is_query, bool):
        raise ValueError(
            "is_query must be a boolean"
        )

    if not isinstance(texts, list):
        raise ValueError(
            "texts must be a list of strings"
        )

    for text in texts:

        if not isinstance(text, str):
            raise ValueError(
                "Every text must be a string"
            )

        if not text.strip():
            raise ValueError(
                "Embedding texts must not be empty"
            )

    # Avoid loading the model for an empty batch.

    if not texts:
        return []

    # Preserve the original E5 prefixes.

    prefix = "query: " if is_query else "passage: "

    inputs = [
        prefix + text
        for text in texts
    ]

    model = get_embedding_model()

    try:

        # Serialize access to the shared model.

        with _encode_lock:

            vectors = model.encode(
                inputs,
                normalize_embeddings=True
            )

            result = vectors.tolist()

    except Exception as exc:

        raise EmbeddingGenerationError(
            "Unable to generate embeddings"
        ) from exc

    # Validate the generated vectors.

    if not isinstance(result, list):
        raise EmbeddingGenerationError(
            "Invalid embedding output"
        )

    if len(result) != len(texts):
        raise EmbeddingGenerationError(
            "Unexpected number of embedding vectors"
        )

    for vector in result:

        if not isinstance(vector, list):
            raise EmbeddingGenerationError(
                "Invalid embedding vector"
            )

        if len(vector) != VECTOR_SIZE:
            raise EmbeddingGenerationError(
                "Invalid embedding vector dimension"
            )

        if not all(
            isinstance(value, (int, float))
            and not isinstance(value, bool)
            and math.isfinite(value)
            for value in vector
        ):
            raise EmbeddingGenerationError(
                "Embedding contains invalid values"
            )

        norm = math.sqrt(
            sum(value * value for value in vector)
        )

        if not math.isclose(
            norm,
            1.0,
            rel_tol=1e-4,
            abs_tol=1e-4
        ):
            raise EmbeddingGenerationError(
                "Embedding vector is not normalized"
            )

    return result
