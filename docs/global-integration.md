# RAG Souverain - Global Integration

## Architecture

The application contains seven services:

- Frontend React
- Backend FastAPI
- MinIO
- Ingestion worker
- RAG Engine
- Qdrant
- Ollama

## Security

- JWT authentication.
- Document ownership verification.
- Persistent SQLite revocation registry.
- Authorization checks before and after RAG generation.
- Two distinct internal REST tokens.
- Internal RAG, Qdrant and Ollama endpoints.

## Configuration

Copy .env.global.example to .env.global.

Replace all placeholder secrets with secure values.
Configure the validated Ollama image.

Never commit real credentials.

## Startup

Validate the configuration:

docker compose --env-file .env.global -p rag-global -f compose.global.yaml config --quiet

Prepare the Ollama model according to docs/ollama-setup.md.

Run scripts/start-global.ps1 after checking disk space
and available memory.

## Access

Frontend: http://127.0.0.1:5173

Backend: http://127.0.0.1:8200/docs

MinIO console: http://127.0.0.1:9201

## Validation

Run scripts/check-global.ps1 after starting the services.

Functional validation scenarios:

1. User authentication.
2. PDF document upload.
3. Automatic ingestion.
4. Authorized RAG query.
5. Source verification.
6. Isolation between users.
7. Document revocation.
8. Synchronized document deletion.
9. Persistence after restart.

Real synchronization and deletion must only be enabled
in the isolated environment during coordinated tests.

## Shutdown

Run scripts/stop-global.ps1.

Persistent volumes are preserved.

## Reference versions

Member 1: ingestion-rag-sync-v2
Member 2: rag-engine-docker-v1
Member 3: application-cloud-v1

## Validation status

Member 3: 43 backend tests passed locally.

Global deployment and end-to-end validation are pending.

Kubernetes manifests for the AI services are coordinated
with Member 2.
