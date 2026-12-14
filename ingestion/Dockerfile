
FROM python:3.11-slim

# Configuration Python et cache Hugging Face
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    HF_HOME=/opt/huggingface \
    HF_HUB_DISABLE_TELEMETRY=1 \
    HF_HUB_DOWNLOAD_TIMEOUT=60 \
    HF_HUB_ETAG_TIMEOUT=60

# Revision identique au modele E5 du Membre 2
ENV EMBEDDING_MODEL=intfloat/multilingual-e5-small \
    TOKENIZER_REVISION=614241f622f53c4eeff9890bdc4f31cfecc418b3

WORKDIR /app/ingestion

# Installation des dependances
COPY requirements.txt .

RUN pip install --no-cache-dir -r requirements.txt

# Telecharger uniquement le tokenizer E5 avec retry
RUN set -eu; \
    for attempt in 1 2 3 4 5; do \
        echo "Tokenizer download attempt ${attempt}/5"; \
        if python -c "import os; from transformers import AutoTokenizer; t = AutoTokenizer.from_pretrained(os.environ['EMBEDDING_MODEL'], revision=os.environ['TOKENIZER_REVISION'], use_fast=True); assert t.encode('passage: Kubernetes'); print('Tokenizer downloaded successfully')"; then \
            break; \
        fi; \
        if [ "$attempt" -eq 5 ]; then \
            echo "Tokenizer download failed after 5 attempts"; \
            exit 1; \
        fi; \
        sleep "$((attempt * 10))"; \
    done

# Activer le fonctionnement hors connexion
ENV HF_HUB_OFFLINE=1 \
    TOKENIZER_LOCAL_ONLY=true

# Verifier le tokenizer local avant de terminer le build
RUN python -c "import os; from transformers import AutoTokenizer; t = AutoTokenizer.from_pretrained(os.environ['EMBEDDING_MODEL'], revision=os.environ['TOKENIZER_REVISION'], use_fast=True, local_files_only=True); assert t.encode('passage: Kubernetes'); print('Offline tokenizer OK')"

# Copier le code de l'ingestion
COPY . .

# Repertoire des donnees persistantes
RUN mkdir -p /app/data/processed

# Demarrer le worker automatique
CMD ["python", "-u", "auto_ingest.py"]
