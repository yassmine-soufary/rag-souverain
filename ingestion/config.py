
import os


# Modele commun avec le Membre 2
EMBEDDING_MODEL = os.getenv(
    "EMBEDDING_MODEL",
    "intfloat/multilingual-e5-small"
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
