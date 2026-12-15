<div align="center">

# RAG Souverain

### Sovereign AI · Secure Document Intelligence · Advanced RAG

A self-hosted, multilingual Retrieval-Augmented Generation platform designed to turn private documents into grounded, traceable answers without relying on external AI inference APIs.

![Python](https://img.shields.io/badge/Python-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-20232A?logo=react&logoColor=61DAFB)
![Qdrant](https://img.shields.io/badge/Qdrant-Vector_Search-DC244C)
![Ollama](https://img.shields.io/badge/Ollama-Local_AI-black)
![Docker](https://img.shields.io/badge/Docker-2496ED?logo=docker&logoColor=white)
![Kubernetes](https://img.shields.io/badge/Kubernetes-326CE5?logo=kubernetes&logoColor=white)
![GitHub Actions](https://img.shields.io/badge/GitHub_Actions-CI%2FCD-2088FF?logo=githubactions&logoColor=white)

**Engineering project — Data Science & Artificial Intelligence | Université Mundiapolis | 2026**

[Overview](#overview) · [Architecture](#architecture) · [Advanced RAG](#advanced-rag) · [Evaluation](#experimental-evaluation) · [Deployment](#deployment) · [Team](#team)

</div>

---

## Overview

RAG Souverain addresses the challenge of using generative AI with sensitive institutional knowledge while retaining control over documents, inference and infrastructure. It combines automated document ingestion, multilingual semantic retrieval, local language-model inference and a permission-aware conversational interface.

The system supports PDF, DOCX and TXT documents and provides source-grounded answers in French, English and Arabic, with explicit abstention when evidence is insufficient. Language quality and factual accuracy remain subject to the limitations of the local model.

## Key features

| Capability | Description |
|---|---|
| Sovereign inference | Local embeddings and LLM inference using open-source models |
| Automated ingestion | Document extraction, chunking and incremental synchronization from MinIO |
| Semantic search | Multilingual dense retrieval using E5 and Qdrant |
| Document permissions | Retrieval restricted to authorized documents, with final scope verification |
| Traceable answers | Server-generated citations based on selected evidence, including page metadata when available |
| Document lifecycle | Revision tracking, idempotent updates and deletion handling |
| Advanced RAG | Adaptive context selection, deduplication and structured generation |
| Conversational interface | Chat, document administration and application-level access control |
| Application V4/V5 | Conversation history and original document names in the separately validated application candidate |
| Infrastructure | Docker, Kubernetes, persistent storage and network policies |
| Quality assurance | Automated tests, CI/CD and reproducible experimental benchmarks |

## Architecture

```mermaid
flowchart TB
    U[User] --> F[Frontend]
    F --> B[FastAPI Application Backend]
    B -->|Authorized document scope| R[FastAPI RAG Engine]
    B -->|Document management| M[(MinIO)]
    M --> I[Ingestion Worker]
    I -->|Chunks and revisions| R
    R --> E[Multilingual E5 Small]
    R -->|Filtered vector search and indexing| Q[(Qdrant)]
    R -->|Revision tracking| S[(SQLite Registry)]
    R -->|Selected evidence| O[Ollama / Qwen2.5:3b]
    O --> R
    R -->|Answer and verified sources| B
```

The platform consists of seven application services. E5 and the revision registry are internal components of the RAG engine, rather than additional standalone services.

### Document lifecycle

```mermaid
flowchart LR
    A[Upload] --> B[MinIO]
    B --> C[Extraction and chunking]
    C --> D[Revision-aware synchronization]
    D --> E[Local embeddings]
    E --> F[(Qdrant)]
```

Incremental synchronization handles new, modified and deleted documents. Revision checks and deletion markers prevent stale operations from silently restoring obsolete content.

### Question-answering pipeline

```mermaid
flowchart TD
    A[Question] --> B[Authentication and permissions]
    B --> C[Verified document scope]
    C --> D[Query embedding]
    D --> E[Filtered Qdrant retrieval]
    E --> F[Context selection and deduplication]
    F --> G[Local structured generation]
    G --> H{Response validation}
    H -->|Accepted| I[Final scope verification]
    H -->|Invalid or insufficient evidence| J[Abstention without citations]
    I -->|Valid scope| K[Answer with server-generated sources]
    I -->|Changed or invalid scope| J
```

This diagram describes the Advanced RAG candidate with its feature flags enabled.

## Technology stack

| Layer | Technologies |
|---|---|
| Frontend | React, Vite |
| Backend and RAG API | Python, FastAPI, Uvicorn |
| Document storage | MinIO, S3-compatible object storage |
| Embeddings | Sentence Transformers, PyTorch CPU, multilingual E5 Small |
| Vector database | Qdrant |
| Local LLM | Ollama, Qwen2.5:3b |
| Revision registry | SQLite |
| Infrastructure | Docker Compose, Kubernetes, Minikube, Calico |
| Testing and delivery | Pytest, GitHub Actions, GHCR |

### AI configuration

| Parameter | Value |
|---|---|
| Embedding model | `intfloat/multilingual-e5-small` |
| Vector dimension | 384 |
| Similarity | Cosine |
| Default retrieval top-k | 5 |
| Generation model | `qwen2.5:3b` |
| Temperature | 0.1 |
| Model context window | 4096 tokens |
| Estimated document context budget | 2200 tokens |
| Maximum generated tokens | 512 |

## Advanced RAG

The M2 Advanced RAG contribution improves evidence selection and generation reliability without replacing the embedding model or LLM, adding external inference services or introducing extra generation calls.

| Version | Improvement |
|---|---|
| V0 | Baseline dense retrieval and fixed context |
| V1 | Adaptive score-gap selection, deduplication and comparison-aware evidence preservation |
| V2 | Language-specific generation instructions |
| V3 | Structured JSON generation, response validation and normalized abstention |
| Final V3 | Compact prompt optimized for short evidence and cross-language answers |

### Adaptive context selection

For ordinary questions, passages are selected according to their score difference from the best retrieved passage:

`best_score - passage_score <= 0.002`

The threshold was selected experimentally. Normalized duplicate text is removed. Comparison questions retain complementary evidence within the available context budget rather than applying the same aggressive score-gap filter.

### Reliable multilingual generation

The local model produces an internal structured response:

```json
{"status": "answer", "text": "Docker Compose uses YAML files."}
```

When evidence is insufficient:

```json
{"status": "abstain", "text": ""}
```

The engine validates the output format, rejects malformed or truncated responses, normalizes abstentions and checks certain unsupported numeric values and invented references. Citations are assembled by the server rather than entrusted to the LLM. These safeguards reduce specific failure modes but do not provide exhaustive semantic fact-checking.

### Feature flags

```dotenv
ADAPTIVE_CONTEXT=true
MULTILINGUAL_GENERATION_V2=true
RELIABLE_GENERATION_V3=true
```

All three flags default to `false` in the code for backward compatibility. Set them in the RAG engine environment to enable the full candidate. V3 generation takes precedence over V2 when both are enabled. Disabling all three restores baseline behavior.

## Experimental evaluation

### Final benchmark — V0 vs. Advanced RAG

The final evaluation used seven documents, 74 indexed chunks and 30 new questions (25 answerable, three out-of-corpus and two ambiguous), resulting in 60 runs across both configurations.

| Metric | Baseline V0 | Final V3 |
|---|---:|---:|
| Recall@1 | 84% | 84% |
| Recall@5 | 96% | 96% |
| Mean reciprocal rank | 0.900 | 0.900 |
| Context recall | 96% | 92% |
| Context precision | 22.4% | **77.2%** |
| Reference citation precision | 22.61% | **77.20%** |
| Automatic answer conformity | 86.67% | **93.33%** |
| Mean sources per response | 3.83 | **1.43** |
| False refusals (answerable questions) | 2/25 | **0/25** |
| Correct out-of-corpus refusals | 3/3 | 3/3 |
| Correct ambiguous-question refusals | 2/2 | 2/2 |
| Median latency (CPU) | 74.728 s | **18.798 s** |
| Mean latency | 80.120 s | **30.080 s** |
| P95 latency | 115.132 s | 101.212 s |

```mermaid
xychart-beta
    title "Context precision and citation precision (%)"
    x-axis [Context, Citations]
    y-axis "Percent" 0 --> 100
    bar [22.4, 22.61]
    bar [77.2, 77.2]
```

*Bars are ordered V0, then final V3 for each metric.*

**Key findings:** context precision increased by 54.8 percentage points, median latency decreased by 74.8%, and average source count decreased by approximately 62.7%. Retrieval Recall@5 remained unchanged, but context recall decreased by four percentage points.

These are measured results for the specified corpus and CPU environment, not universal performance guarantees. Automatic conformity is not equivalent to human-verified factual accuracy. Full human review remains pending, and additional manual tests revealed French comparison false refusals outside the benchmark.

## Security and data sovereignty

- Local document storage, embeddings and generation; no external AI inference API is required.
- Separate internal service tokens for the application backend and ingestion worker.
- Permission-aware Qdrant retrieval and verification of authorized document revisions.
- Final scope verification before publishing answers and citations.
- Persistent revision registry and deletion markers.
- Structured abstention without sources when evidence or validation is insufficient.
- Kubernetes network policies restricting internal service access.
- Secrets supplied through deployment configuration rather than committed credentials.

The acceptance tests included authorized and forbidden documents, cross-user access, permission revocation, deletion, malformed model output and prompt-injection scenarios. No document leakage was observed in the tested cases. Some failure and concurrency scenarios were simulated; this is not an exhaustive security audit.

## Testing and validation

| Test campaign | Reported result |
|---|---|
| RAG engine — baseline configuration | 307 passed, 1 skipped |
| RAG engine — Advanced RAG configuration | 307 passed, 1 skipped |
| Application backend | 43 passed |
| Ingestion synchronization/client | 40 passed |
| Collective network-policy assertions | 19/19 passed |
| Advanced RAG Docker acceptance | Seven isolated services, 74 indexed chunks |

The two RAG campaigns overlap and should not be summed as unique tests. One physical Qdrant recovery test was skipped to avoid disrupting an existing instance. These are previously reported local validation results, not a claim that the latest GitHub Actions run has passed.

## Deployment

### Prerequisites

- Git and Python
- Docker with Docker Compose
- Sufficient CPU, RAM and persistent disk space for the local models
- For Kubernetes: kubectl, Minikube or a compatible cluster, and the configured network plugin
- Repository access and locally configured service credentials

### Clone the repository

```bash
git clone https://github.com/yassmine-soufary/rag-souverain.git
cd rag-souverain
```

### Docker Compose

Use the collective integration branch and its environment examples. Configure the required credentials and service settings locally before starting the stack.

```bash
docker compose -f compose.global.yaml config --quiet
docker compose -f compose.global.yaml up -d
docker compose -f compose.global.yaml ps
```

Follow the branch-specific deployment documentation for image availability, model initialization, frontend access and any additional Compose overrides. Do not reuse test credentials in a shared environment.

### Kubernetes

The stable collective deployment uses seven services, persistent volume claims, health probes, resource constraints and Calico network policies. The validated local profile is `rag-global-k8s`, with namespace `rag-souverain`.

Read-only checks for the existing deployment:

```bash
kubectl --context rag-global-k8s -n rag-souverain get pods,svc,pvc
kubectl --context rag-global-k8s -n rag-souverain get networkpolicy
```

Use the validated branch-specific manifests and deployment procedure for installation or upgrades. Do not apply all manifests blindly to an existing cluster.

### CI/CD

GitHub Actions supports automated testing, container image construction and delivery to GHCR. The latest integration checks must be reviewed before merging the Advanced RAG candidate.

## Repository guide

| Path | Purpose |
|---|---|
| `backend/` | Application API, authentication and document permissions |
| `rag/` | Embeddings, retrieval, generation, citations and document revisions |
| `rag/context_selector.py` | Adaptive context selection |
| `rag/multilingual_generation.py` | Multilingual prompt logic |
| `rag/reliability.py` | Structured generation and validation |
| `tests/` | RAG automated tests, including Advanced RAG regression tests |
| `k8s/` | Kubernetes manifests |
| `.github/workflows/` | CI/CD workflows |
| `compose.global.yaml` | Collective Docker Compose configuration |
| `docs/` | Technical documentation and integration contracts |

The Advanced RAG files are available on its feature branch until integration is completed. Consult the selected branch for its complete directory structure.

## Team

| Member | Role | Main responsibilities |
|---|---|---|
| Hafsa Mottaki | M1 — Data & Ingestion | Document extraction, chunking, MinIO and incremental synchronization |
| [Aya Kmaiti](https://github.com/Ayakmaiti) | M2 — AI & RAG Engine | Local embeddings and LLM, Qdrant, secure RAG API, revisions, citations, Advanced RAG, experimental evaluation and engine industrialization |
| [Yassmine Soufary](https://github.com/yassmine-soufary) | M3 — Application & Orchestration | Backend, frontend, authentication, permissions, conversation history and global orchestration |

Docker/Kubernetes integration, end-to-end validation and delivery are collaborative activities.

## Project status

| Component | Status |
|---|---|
| Initial RAG engine and collective deployment | Validated in the reported Docker and Kubernetes campaigns |
| Advanced RAG final V3 | Published and validated in isolated Docker acceptance |
| Advanced RAG integration | Git merge simulation reported conflict-free; CI and functional compatibility to be confirmed |
| Kubernetes demonstration | Existing validated deployment retained for the defense |

- Advanced RAG branch: [`feature/m2-advanced-rag`](https://github.com/yassmine-soufary/rag-souverain/tree/feature/m2-advanced-rag)
- M2 final implementation commit: [`2cf6fe3`](https://github.com/yassmine-soufary/rag-souverain/commit/2cf6fe3cc593ddf15680c59548e9e5ae6a599969)
- Integration target: `feature/global-integration`

## Limitations and future work

The current system still exhibits occasional factual errors, false refusals, imperfect Arabic grammar and high tail latency on complex CPU-based queries. The final benchmark is limited in size, and human evaluation is not yet complete. The Advanced RAG candidate has not been validated on the collective Kubernetes deployment.

Future research may explore hybrid retrieval, reranking, better complementary evidence selection, semantic faithfulness evaluation, GPU acceleration, observability and larger multilingual benchmarks. These are proposed extensions, not implemented features.

---

<div align="center">

**RAG Souverain — Private knowledge, local intelligence, traceable answers.**

Université Mundiapolis · Engineering Cycle · Data Science & AI · 2026

</div>
