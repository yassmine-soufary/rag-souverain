
import os


# Qdrant configuration
QDRANT_URL = os.getenv(
    "QDRANT_URL",
    "http://localhost:6333"
)

COLLECTION_NAME = os.getenv(
    "QDRANT_COLLECTION",
    "documents"
)

QDRANT_TIMEOUT = 30


# Embedding configuration
VECTOR_SIZE = 384
BATCH_SIZE = 16


# Retrieval configuration
DEFAULT_TOP_K = 5
MAX_TOP_K = 50


# Ollama configuration
OLLAMA_URL = os.getenv(
    "OLLAMA_URL",
    "http://localhost:11434/api/generate"
)

LLM_MODEL = os.getenv(
    "LLM_MODEL",
    "qwen2.5:1.5b"
)

OLLAMA_TIMEOUT = 180
