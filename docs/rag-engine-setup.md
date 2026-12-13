# RAG Engine - Setup and Integration Guide

## 1. Purpose

Local startup and integration guide for Member 2,
AI and RAG Engine.

The engine provides:

- Revisioned document indexing and updates.
- Revisioned document deletion.
- Remote document inventory.
- Persistent SQLite revision tracking.
- Multilingual embeddings.
- Authorized vector retrieval.
- Local answer generation with Ollama.
- Internal service authentication.
- Operational health checks.

API contract: [REST API Contract](rag-api-contract.md).

## 2. Reference Versions

Repository:
https://github.com/yassmine-soufary/rag-souverain/

RAG Engine branch: feature/rag-engine

The exact RAG Engine commit must be communicated
after the final commit and push.

Validated Member 1 baseline:

- Tag: ingestion-rag-sync-v2
- Commit: 007a72f218292a99da2ed28a24420194f680635a

## 3. Prerequisites

- Git.
- Python.
- Docker Desktop or Docker Engine.
- Qdrant.
- Ollama.
- Local multilingual embedding model.

Validated local Python version: 3.14.8.

Linux Python 3.11 is the intended deployment target.
Its compatibility validation remains pending.

## 4. Retrieve the Project

For a new checkout:

    git clone --branch feature/rag-engine https://github.com/yassmine-soufary/rag-souverain.git
    cd rag-souverain

For an existing checkout, preserve local changes
before updating or switching branches.

## 5. Install Dependencies

Use a dedicated Python environment when supported.

Windows PowerShell:

    python -m venv .venv-rag
    .\.venv-rag\Scripts\python.exe -m pip install -r requirements-rag.txt
    .\.venv-rag\Scripts\python.exe -m pip check

A previous Windows Python 3.11 environment encountered
an application-control restriction affecting native
Python dependencies.

Do not disable operating system security protections.

The validated local environment used Python 3.14.8.

A fresh virtual environment startup has not yet
been fully validated.

## 6. Qdrant

Validated server: qdrant/qdrant:v1.15.5

Validated client: qdrant-client==1.15.1

First inspect existing containers:

    docker ps -a

If a compatible Qdrant instance is already running,
reuse it without deleting existing collections.

Only if no suitable instance exists and port 6333
is available, create a dedicated instance:

    docker volume create rag_qdrant_local_data
    docker run -d --name rag-qdrant-local -p 127.0.0.1:6333:6333 --mount source=rag_qdrant_local_data,target=/qdrant/storage qdrant/qdrant:v1.15.5

Check readiness:

    Invoke-RestMethod http://127.0.0.1:6333/readyz

Vector configuration:

- Dimension: 384.
- Distance: Cosine.
- Default collection: documents.

Always use a separate collection and SQLite database
for integration testing.

Never delete an existing production collection.

## 7. Ollama

Install Ollama using the official distribution.

Download the generation model:

    ollama pull qwen2.5:3b

List available models:

    ollama list

Start Ollama only if its service is not running:

    ollama serve

Default service URL: http://127.0.0.1:11434

Default generation model: qwen2.5:3b

See [Ollama setup](ollama-setup.md).

## 8. Embedding Model

Model: intfloat/multilingual-e5-small

Vector dimension: 384.

Download the model using the same Python environment
that will run the RAG Engine:

    .\.venv-rag\Scripts\python.exe -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('intfloat/multilingual-e5-small')"

Initial model downloads require network access.

After downloading the model, offline operation
can be enabled.

See [Embeddings](embeddings.md).

## 9. RAG Engine Configuration

Configure the following variables in the same
PowerShell terminal used to start the API.

For a new isolated integration environment:

    $env:RAG_HOST = "127.0.0.1"
    $env:RAG_PORT = "8001"
    $env:QDRANT_URL = "http://127.0.0.1:6333"

    $runId = [guid]::NewGuid().ToString("N")
    $env:QDRANT_COLLECTION = "documents_rag_integration_$runId"

    $stateRoot = Join-Path $env:TEMP "rag-integration-$runId"
    New-Item -ItemType Directory -Path $stateRoot | Out-Null
    $env:RAG_STATE_DB = Join-Path $stateRoot "revisions.sqlite3"

    $env:OLLAMA_BASE_URL = "http://127.0.0.1:11434"
    $env:LLM_MODEL = "qwen2.5:3b"
    $env:OLLAMA_TIMEOUT = "180"
    $env:HF_HUB_OFFLINE = "1"

Configure two distinct internal credentials:

    $env:RAG_INGESTION_TOKEN = Read-Host "Enter ingestion token"
    $env:RAG_BACKEND_TOKEN = Read-Host "Enter backend token"

Enter the credentials privately in a trusted terminal.
Read-Host in this example does not mask input.

Do not use placeholder values as real credentials.

The ingestion token must match the Member 1 token.
The backend token must match the Member 3 token.

Both tokens must be non-empty and distinct.

Do not commit real credentials.

The configuration above creates a NEW environment.

When restarting an existing environment, reuse its
original collection, SQLite database and credentials.

Do not create a new database for a collection that
already contains synchronized documents.

## 10. Start FastAPI

Check that port 8001 is available:

    Get-NetTCPConnection -LocalPort 8001 -State Listen -ErrorAction SilentlyContinue

If another service occupies this port, identify it
before proceeding. Do not start a second instance.

From the configured terminal:

    .\.venv-rag\Scripts\python.exe -m uvicorn rag.main:app --host 127.0.0.1 --port 8001 --workers 1 --no-access-log

Use a single worker.

Do not enable automatic reload during integration.

API documentation:
http://127.0.0.1:8001/docs

OpenAPI:
http://127.0.0.1:8001/openapi.json

## 11. Health Checks

From another terminal:

    Invoke-RestMethod http://127.0.0.1:8001/health/live
    Invoke-RestMethod http://127.0.0.1:8001/health/ready

Liveness confirms that the API process responds.

Readiness confirms that required indexing
dependencies are available.

Wait for HTTP 200 readiness before starting ingestion.

If readiness repeatedly returns SERVICE_NOT_READY,
inspect the configured database, Qdrant connection
and local embedding model availability.

Do not launch additional API instances to resolve
a readiness failure.

Generation health requires the backend token.

## 12. REST Endpoints

| Method | Endpoint | Authentication |
|---|---|---|
| GET | /health/live | Public |
| GET | /health/ready | Public |
| GET | /health | Internal token |
| GET | /health/generation | Backend token |
| PUT | /internal/documents/{document_id} | Ingestion token |
| DELETE | /internal/documents/{document_id}?revision=N | Ingestion token |
| GET | /internal/documents | Ingestion token |
| POST | /rag/query | Backend token |

Internal authentication header:

    Authorization: Bearer TOKEN

See the REST contract for schemas, revision rules
and error responses.

## 13. Member 1 Integration

The following values belong in the ingestion
worker environment configuration file.

They are NOT PowerShell commands.

    RAG_SYNC_ENABLED=true
    RAG_ENGINE_URL=http://127.0.0.1:8001
    RAG_INTERNAL_TOKEN=REPLACE_WITH_INGESTION_TOKEN
    RAG_HTTP_TIMEOUT=180
    RAG_RECONCILE_INTERVAL=300

Replace the token placeholder privately.

The worker token must equal RAG_INGESTION_TOKEN
configured in the RAG Engine.

For a Docker Desktop worker accessing the host:

    RAG_ENGINE_URL=http://host.docker.internal:8001

Host connectivity depends on the Docker environment.

Verify connectivity before starting synchronization.

Do not disable firewall protections or expose
the internal API publicly.

The worker also requires its own MinIO configuration.

Start the worker only after RAG readiness succeeds.

## 14. Member 3 Integration

Backend environment file configuration:

    RAG_API_URL=http://127.0.0.1:8001
    RAG_INTERNAL_TOKEN=REPLACE_WITH_BACKEND_TOKEN
    RAG_TIMEOUT_SECONDS=210

These values are NOT PowerShell commands.

The backend token must equal RAG_BACKEND_TOKEN
configured in the RAG Engine.

The backend must calculate authorized document IDs
from trusted server-side authorization information.

The proposed 210-second timeout is provisional.

Real backend integration remains pending.

## 15. Validated Integration Scope

The isolated Member 1 and Member 2 integration
validated:

- MinIO upload and automatic ingestion.
- REST synchronization and Qdrant indexing.
- SQLite revision persistence.
- Authorized retrieval and local generation.
- Automatic document update propagation.
- Automatic document deletion propagation.
- Persistent deleted tombstones.
- Automatic reconciliation of a missing vector.

Document update verification included operator
confirmation.

Deletion was validated after synchronization,
not as immediate backend authorization revocation.

The existing production collection retained 72 points.

Selected validation suites recorded 272 successful
checks, including 176 essential tests.

Final essential test run:

- Passed: 176.
- Failed: 0.
- Duration: 2.35 seconds.

## 16. Known Limitations

- RAG Engine Docker packaging remains pending.
- Linux Python 3.11 validation remains pending.
- Fresh virtual environment startup remains unverified.
- CPU benchmarks and resource sizing remain pending.
- Final production timeouts remain pending.
- Real Member 3 integration remains pending.
- Persistent backend authorization exclusion is required.
- Final backend authorization revalidation is required.
- Multilingual generation quality is not guaranteed.
- Legacy Qdrant recovery tests were not all rerun.
- Local HTTP configuration is not production hardened.

A local startup attempt during documentation work
encountered an initialization failure whose exact
cause was not established.

The accidentally created service and temporary
Qdrant resources were removed.

This guide describes a local integration baseline,
not a production deployment certification.

## 17. Stop and Preserve the Environment

Stop the RAG API with Ctrl+C in its terminal.

Stop only the dedicated services that you created.

Preserve the SQLite database and corresponding
Qdrant collection when integration must be resumed.

Delete temporary resources only after verifying
their exact identity and confirming that they contain
no production data.

## 18. Related Documentation

- [REST API Contract](rag-api-contract.md)
- [RAG Pipeline](rag-pipeline.md)
- [Embeddings](embeddings.md)
- [Ollama Setup](ollama-setup.md)
