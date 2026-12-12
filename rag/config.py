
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

LLM_MODEL = os.getenv("LLM_MODEL", "qwen2.5:3b")
OLLAMA_TIMEOUT = 180


# LLM generation configuration
LLM_TEMPERATURE = 0.1

LLM_NUM_CTX = 4096

LLM_NUM_PREDICT = 512


# RAG context configuration
MAX_CONTEXT_TOKENS = 2200
