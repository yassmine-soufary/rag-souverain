
import os


# Modele commun avec le Membre 2
EMBEDDING_MODEL = os.getenv(
    "EMBEDDING_MODEL",
    "intfloat/multilingual-e5-small"
)

TOKENIZER_REVISION = os.getenv(
    "TOKENIZER_REVISION",
    "614241f622f53c4eeff9890bdc4f31cfecc418b3"
)

EMBEDDING_DIMENSION = 384
# Limite du modele E5
MODEL_MAX_TOKENS = 512

# Parametres experimentaux du chunking
CHUNK_MAX_TOKENS = int(
    os.getenv("CHUNK_MAX_TOKENS", "384")
)

CHUNK_OVERLAP_TOKENS = int(
    os.getenv("CHUNK_OVERLAP_TOKENS", "48")
)
CHUNK_MIN_TOKENS = int(
    os.getenv("CHUNK_MIN_TOKENS", "32")
)
if not 0 < CHUNK_MIN_TOKENS <= CHUNK_MAX_TOKENS:
    raise ValueError("Taille minimale invalide")
PASSAGE_PREFIX = "passage: "
QUERY_PREFIX = "query: "

TOKENIZER_LOCAL_ONLY = (
    os.getenv("TOKENIZER_LOCAL_ONLY", "false").lower()
    == "true"
)


if not 0 < CHUNK_MAX_TOKENS <= MODEL_MAX_TOKENS:
    raise ValueError("Taille maximale invalide")

if not 0 <= CHUNK_OVERLAP_TOKENS < CHUNK_MAX_TOKENS:
    raise ValueError("Overlap invalide")


# Configuration de la synchronisation RAG

RAG_SYNC_ENABLED = (
    os.getenv("RAG_SYNC_ENABLED", "false").lower()
    == "true"
)

RAG_ENGINE_URL = os.getenv(
    "RAG_ENGINE_URL",
    "http://localhost:8001"
)

RAG_INTERNAL_TOKEN = os.getenv(
    "RAG_INTERNAL_TOKEN",
    ""
)

RAG_HTTP_TIMEOUT = int(
    os.getenv("RAG_HTTP_TIMEOUT", "180")
)

if RAG_HTTP_TIMEOUT <= 0:
    raise ValueError("Timeout RAG invalide")


# Frequence de reconciliation avec le moteur RAG

RAG_RECONCILE_INTERVAL = int(
    os.getenv("RAG_RECONCILE_INTERVAL", "300")
)

if RAG_RECONCILE_INTERVAL <= 0:
    raise ValueError(
        "Intervalle de reconciliation invalide"
    )
