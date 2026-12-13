# RAG Souverain - Member 2
# CPU-only RAG Engine

FROM python:3.11-slim

LABEL org.opencontainers.image.title="RAG Souverain Engine"
LABEL org.opencontainers.image.description="Local multilingual RAG REST API"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    HF_HOME=/opt/huggingface \
    HF_HUB_DISABLE_TELEMETRY=1 \
    CUDA_VISIBLE_DEVICES="" \
    TOKENIZERS_PARALLELISM=false

WORKDIR /app

# Runtime system libraries
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        ca-certificates \
        libgomp1 \
    && rm -rf /var/lib/apt/lists/*

# Install CPU-only PyTorch first
RUN python -m pip install \
    --index-url https://download.pytorch.org/whl/cpu \
    torch==2.15.0

# Install the validated Python dependency baseline
COPY requirements-rag.txt /app/requirements-rag.txt

RUN python -m pip install -r requirements-rag.txt \
    && python -m pip check \
    && python -c "import torch; assert torch.version.cuda is None; print(torch.__version__)"

# Create a dedicated non-root runtime user
RUN groupadd --gid 10001 rag \
    && useradd --uid 10001 --gid 10001 --create-home --shell /usr/sbin/nologin rag \
    && mkdir -p /opt/huggingface /app/data/state \
    && chown -R 10001:10001 /opt/huggingface /app/data/state

USER 10001:10001

# Preload the multilingual embedding model
ARG EMBEDDING_REVISION=614241f622f53c4eeff9890bdc4f31cfecc418b3

RUN python -c "from sentence_transformers import SentenceTransformer; model = SentenceTransformer('intfloat/multilingual-e5-small', revision='${EMBEDDING_REVISION}', device='cpu'); print('Embedding model preloaded')"

# Runtime configuration
ENV HF_HUB_OFFLINE=1 \
    TRANSFORMERS_OFFLINE=1 \
    EMBEDDING_LOCAL_ONLY=true \
    EMBEDDING_MODEL=/opt/huggingface/hub/models--intfloat--multilingual-e5-small/snapshots/${EMBEDDING_REVISION} \
    RAG_HOST=0.0.0.0 \
    RAG_PORT=8001 \
    RAG_STATE_DB=/app/data/state/revisions.sqlite3 \
    QDRANT_URL=http://qdrant:6333 \
    QDRANT_COLLECTION=documents \
    OLLAMA_BASE_URL=http://ollama:11434 \
    OLLAMA_MODEL=qwen2.5:3b \
    OLLAMA_TIMEOUT=180

# Copy only application source files
COPY rag/*.py /app/rag/

EXPOSE 8001

# Readiness probe
HEALTHCHECK --interval=30s --timeout=10s --start-period=180s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8001/health/ready', timeout=5).close()"]

# Single worker for revision registry consistency
CMD ["python", "-m", "uvicorn", "rag.main:app", "--host", "0.0.0.0", "--port", "8001", "--workers", "1", "--no-access-log"]
