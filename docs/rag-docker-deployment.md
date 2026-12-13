# RAG Engine - Docker CPU Deployment

## 1. Overview

Member 2 provides a local multilingual RAG REST API.

The isolated Docker deployment includes:

- FastAPI RAG Engine
- Qdrant vector database
- Ollama local inference server
- SQLite revision registry
- Persistent Docker volumes

No external inference API is required.

## 2. Runtime components

| Component | Version or configuration |
|---|---|
| RAG image | rag-engine:cpu-v1 |
| Python | 3.11 |
| Qdrant | v1.15.5 |
| Ollama | 0.11.10 |
| LLM | qwen2.5:3b |
| Observed model ID | 357c53fb659c |
| Embeddings | intfloat/multilingual-e5-small |
| Vector dimension | 384 |
| Context window | 4096 |
| Inference processor | 100% CPU |

## 3. Deployment files

- rag/Dockerfile
- rag/Dockerfile.dockerignore
- requirements-rag.txt
- compose.rag.yml
- .env.rag.docker.example

The embedding model is preloaded during image build.
Embedding inference uses the local model cache.
Ollama model installation requires an initial download.

## 4. Environment configuration

Copy .env.rag.docker.example to .env.rag.docker.local.

Generate two distinct strong random tokens:

- BACKEND_RAG_TOKEN
- INGESTION_RAG_TOKEN

Never commit the private environment file.

The Compose configuration maps these tokens to
RAG_BACKEND_TOKEN and RAG_INGESTION_TOKEN.

Backend and ingestion each receive their respective
token through RAG_INTERNAL_TOKEN.

## 5. Build

    docker build -f rag/Dockerfile -t rag-engine:cpu-v1 .

## 6. Startup

Run the following commands from the repository root.

    docker compose --project-name rag-m2 --env-file .env.rag.docker.local -f compose.rag.yml config --quiet

    docker compose --project-name rag-m2 --env-file .env.rag.docker.local -f compose.rag.yml up -d qdrant ollama

    docker compose --project-name rag-m2 --env-file .env.rag.docker.local -f compose.rag.yml exec -T ollama ollama pull qwen2.5:3b

    docker compose --project-name rag-m2 --env-file .env.rag.docker.local -f compose.rag.yml up -d --wait --wait-timeout 240 rag-engine

## 7. Network and API

Host test endpoint: http://127.0.0.1:8002

Internal Compose endpoint: http://rag-engine:8001

Qdrant and Ollama are not published to the host
by this isolated Compose configuration.

Public health endpoints:

- GET /health/live
- GET /health/ready

Authenticated endpoints:

- GET /health
- GET /health/generation
- GET /internal/documents
- PUT /internal/documents/{document_id}
- DELETE /internal/documents/{document_id}
- POST /rag/query

See rag-api-contract.md for the API contract.

## 8. Persistence

Docker named volumes:

- rag_state
- qdrant_data
- ollama_data

SQLite path:

    /app/data/state/revisions.sqlite3

The functional integration test verified persistence
after restarting all three services.

Container recreation and disaster recovery were
not evaluated by this Docker test.

## 9. Functional validation

Validated:

- REST document indexing
- Qdrant inventory
- Authorized retrieval and generation
- Missing token rejection
- Wrong service token rejection
- Unknown document exclusion
- CPU-only generation
- Persistence after restart
- Document deletion and exclusion

The existing production collection retained 72 vectors.
The host production state directory remained absent.

## 10. CPU benchmark

Three synthetic documents were indexed.
Two sequential queries were executed per language.

| Language | Indexing | Query 1 | Query 2 |
|---|---:|---:|---:|
| English | 0.134 s | 7.136 s | 17.121 s |
| French | 0.193 s | 18.809 s | 21.491 s |
| Arabic | 0.201 s | 21.763 s | 20.787 s |

Summary:

- Queries: 6
- Expected code found: 6/6
- Correct sources: 6/6
- Mean latency: 17.851 s
- Median latency: 19.798 s
- Minimum latency: 7.136 s
- Maximum latency: 21.763 s
- Post-restart functional latency: 24.613 s
- Resource samples: 105
- Sampling errors: 0

Raw results: rag-docker-benchmark.json

## 11. Observed resource usage

| Service | Max sampled CPU | Max sampled RAM |
|---|---:|---:|
| RAG Engine | 43.97% | 750.90 MiB |
| Qdrant | 2.52% | 45.14 MiB |
| Ollama | 610.61% | 2209.79 MiB |

A previous functional test observed Ollama memory
usage of 3.991 GiB after generation.

Docker CPU percentages are relative to logical CPUs.
Sampled maximums are not guaranteed absolute peaks.

## 12. Docker resource limits

| Service | CPU | RAM |
|---|---:|---:|
| RAG Engine | 2 | 3 GiB |
| Qdrant | 2 | 2 GiB |
| Ollama | 6 | 6 GiB |
| Total | 10 | 11 GiB |

## 13. Proposed Kubernetes resources

| Service | CPU request | CPU limit | RAM request | RAM limit |
|---|---:|---:|---:|---:|
| RAG Engine | 500m | 2 | 1Gi | 3Gi |
| Qdrant | 250m | 2 | 256Mi | 2Gi |
| Ollama | 2 | 6 | 4Gi | 6Gi |

Proposed persistent storage:

- RAG state: 1Gi
- Qdrant data: 5Gi
- Ollama models: 10Gi

These settings require cluster validation.

## 14. Timeouts

- Qdrant: 30 seconds
- Ollama: 180 seconds
- Backend to RAG: 210 seconds
- Ingestion to RAG: 180 seconds

These are prototype configuration values,
not guaranteed end-to-end deadlines.

## 15. Integration with Member 1 and Member 3

Use the shared internal Docker network in the
final seven-service deployment.

RAG_ENGINE_URL=http://rag-engine:8001
RAG_API_URL=http://rag-engine:8001

The isolated host port 8002 may conflict with
the backend host port.

Do not duplicate MinIO or the ingestion service.
Exchange tokens securely outside Git.

## 16. Shutdown

    docker compose --project-name rag-m2 --env-file .env.rag.docker.local -f compose.rag.yml down

Do not use down -v unless permanent volume
deletion is explicitly intended.

## 17. Validation limitations

The benchmark uses six sequential queries
over three short synthetic documents.

It does not establish:

- Concurrent user capacity
- Large corpus scalability
- Exhaustive multilingual answer quality
- Production security certification
- Full seven-service integration
- Kubernetes deployment correctness

The selected model and resource limits are
appropriate for continued prototype integration.
