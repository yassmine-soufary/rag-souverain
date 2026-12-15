
import os
from pathlib import Path
from urllib.parse import urlsplit


# Environment variable helpers

def _get_text(name, default):

    value = os.getenv(name, default).strip()

    if not value:
        raise ValueError(f"{name} must not be empty")

    return value


def _get_int(name, default, minimum=1, maximum=None):

    raw_value = os.getenv(name, str(default))

    try:
        value = int(raw_value)

    except ValueError as exc:
        raise ValueError(
            f"{name} must be an integer"
        ) from exc

    if value < minimum:
        raise ValueError(
            f"{name} must be >= {minimum}"
        )

    if maximum is not None and value > maximum:
        raise ValueError(
            f"{name} must be <= {maximum}"
        )

    return value


def _get_bool(name, default):

    raw_value = os.getenv(
        name,
        "true" if default else "false"
    ).strip().lower()

    if raw_value in ("true", "1", "yes", "on"):
        return True

    if raw_value in ("false", "0", "no", "off"):
        return False

    raise ValueError(
        f"{name} must be a valid boolean"
    )


def _validate_http_url(name, value):

    try:
        parsed = urlsplit(value)

        if parsed.scheme not in ("http", "https"):
            raise ValueError

        if not parsed.hostname:
            raise ValueError

        if parsed.username or parsed.password:
            raise ValueError

        if parsed.query or parsed.fragment:
            raise ValueError

        # Validate the port when explicitly provided.
        _ = parsed.port

    except ValueError as exc:
        raise ValueError(
            f"{name} must be a valid HTTP or HTTPS URL"
        ) from exc

    return value


# Project paths

PROJECT_ROOT = Path(__file__).resolve().parent.parent


# REST API configuration

RAG_HOST = _get_text(
    "RAG_HOST",
    "0.0.0.0"
)

RAG_PORT = _get_int(
    "RAG_PORT",
    8001,
    minimum=1,
    maximum=65535
)


# Internal authentication configuration
# Secrets must be provided through environment variables.

RAG_BACKEND_TOKEN = os.getenv(
    "RAG_BACKEND_TOKEN",
    ""
).strip()

RAG_INGESTION_TOKEN = os.getenv(
    "RAG_INGESTION_TOKEN",
    ""
).strip()


def validate_api_security():

    if not RAG_BACKEND_TOKEN:
        raise ValueError(
            "RAG_BACKEND_TOKEN is required"
        )

    if not RAG_INGESTION_TOKEN:
        raise ValueError(
            "RAG_INGESTION_TOKEN is required"
        )

    if RAG_BACKEND_TOKEN == RAG_INGESTION_TOKEN:
        raise ValueError(
            "Backend and ingestion tokens must be different"
        )


# Persistent revision registry configuration

RAG_STATE_DB = Path(
    _get_text(
        "RAG_STATE_DB",
        str(
            PROJECT_ROOT
            / "data"
            / "state"
            / "revisions.sqlite3"
        )
    )
).expanduser()


# Qdrant configuration

QDRANT_URL = _validate_http_url(
    "QDRANT_URL",
    _get_text(
        "QDRANT_URL",
        "http://localhost:6333"
    )
)

COLLECTION_NAME = _get_text(
    "QDRANT_COLLECTION",
    "documents"
)

QDRANT_TIMEOUT = _get_int(
    "QDRANT_TIMEOUT",
    30
)


# Embedding configuration

EMBEDDING_MODEL = _get_text(
    "EMBEDDING_MODEL",
    "intfloat/multilingual-e5-small"
)

EMBEDDING_LOCAL_ONLY = _get_bool(
    "EMBEDDING_LOCAL_ONLY",
    True
)

# Keep the existing vector compatibility.

VECTOR_SIZE = 384
BATCH_SIZE = 16


# Retrieval configuration

DEFAULT_TOP_K = 5
MAX_TOP_K = 50


# Ollama configuration

OLLAMA_BASE_URL = _validate_http_url(
    "OLLAMA_BASE_URL",
    _get_text(
        "OLLAMA_BASE_URL",
        "http://localhost:11434"
    )
).rstrip("/")

# Preserve the legacy OLLAMA_URL override.

OLLAMA_URL = _validate_http_url(
    "OLLAMA_URL",
    _get_text(
        "OLLAMA_URL",
        f"{OLLAMA_BASE_URL}/api/generate"
    )
)

# OLLAMA_MODEL takes precedence over the legacy LLM_MODEL.

OLLAMA_MODEL = _get_text(
    "OLLAMA_MODEL",
    os.getenv(
        "LLM_MODEL",
        "qwen2.5:3b"
    )
)

LLM_MODEL = OLLAMA_MODEL

OLLAMA_TIMEOUT = _get_int(
    "OLLAMA_TIMEOUT",
    180
)


# LLM generation configuration

LLM_TEMPERATURE = 0.1

LLM_NUM_CTX = 4096

LLM_NUM_PREDICT = 512


# RAG context configuration

MAX_CONTEXT_TOKENS = 2200


# ==================================================
# Operational health configuration
# ==================================================

HEALTH_CHECK_TIMEOUT = _get_int(
    "HEALTH_CHECK_TIMEOUT",
    3,
    minimum=1,
    maximum=10,
)


# ==================================================
# API resource and request limits
# ==================================================

MAX_QUERY_BODY_BYTES = _get_int(
    "MAX_QUERY_BODY_BYTES",
    1024 * 1024,
    minimum=1024,
    maximum=16 * 1024 * 1024,
)

MAX_INDEX_BODY_BYTES = _get_int(
    "MAX_INDEX_BODY_BYTES",
    32 * 1024 * 1024,
    minimum=1024,
    maximum=128 * 1024 * 1024,
)

MAX_QUESTION_LENGTH = _get_int(
    "MAX_QUESTION_LENGTH",
    4000,
    minimum=1,
    maximum=32000,
)

MAX_QUERY_DOCUMENTS = _get_int(
    "MAX_QUERY_DOCUMENTS",
    1000,
    minimum=1,
    maximum=10000,
)

MAX_INDEX_CHUNKS = _get_int(
    "MAX_INDEX_CHUNKS",
    10000,
    minimum=1,
    maximum=50000,
)


# ==================================================
# Application logging
# ==================================================

import os as _logging_os

RAG_LOG_LEVEL = _logging_os.getenv(
    "RAG_LOG_LEVEL",
    "INFO",
).strip().upper()

if RAG_LOG_LEVEL not in {
    "DEBUG",
    "INFO",
    "WARNING",
    "ERROR",
    "CRITICAL",
}:
    raise ValueError("Invalid RAG_LOG_LEVEL.")

ADAPTIVE_CONTEXT = _get_bool("ADAPTIVE_CONTEXT", False)
CONTEXT_SCORE_GAP = 0.002
MULTILINGUAL_GENERATION_V2 = _get_bool("MULTILINGUAL_GENERATION_V2", False)
RELIABLE_GENERATION_V3 = _get_bool("RELIABLE_GENERATION_V3", False)
