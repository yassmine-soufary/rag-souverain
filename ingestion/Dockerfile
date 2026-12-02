
FROM python:3.11-slim

# Configuration Python et cache Hugging Face
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    HF_HOME=/opt/huggingface \
    HF_HUB_DISABLE_TELEMETRY=1

WORKDIR /app/ingestion

# Installation des dependances
COPY requirements.txt .

RUN pip install --no-cache-dir -r requirements.txt

# Telecharger uniquement le tokenizer E5
RUN python -c "from transformers import AutoTokenizer; AutoTokenizer.from_pretrained('intfloat/multilingual-e5-small', use_fast=True)"

# Activer le fonctionnement hors connexion
ENV HF_HUB_OFFLINE=1 \
    TOKENIZER_LOCAL_ONLY=true \
    EMBEDDING_MODEL=intfloat/multilingual-e5-small

# Copier le code de l'ingestion
COPY . .

# Repertoire des donnees persistantes
RUN mkdir -p /app/data/processed

# Demarrer le worker automatique
CMD ["python", "-u", "auto_ingest.py"]
