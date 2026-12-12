# RAG Souverain — RAG Pipeline and Local LLM Generation

## 1. Overview

**Project:** RAG Souverain  
**Module:** Cloud Computing et Déploiement des Modèles IA  
**Responsibility:** Member 2 — AI & RAG Engine  
**Branch:** `feature/rag-engine`

The RAG engine implements a local, multilingual document-based question-answering pipeline using semantic retrieval, document-level access filtering and local LLM inference.

The main objective is to generate answers from authorized document passages without sending their contents to an external LLM API.

## 2. Architecture

```text
User Question (FR / EN / AR)
             |
             v
    Language Detection
             |
             v
     Query Normalization
             |
             v
   Multilingual E5 Embeddings
             |
             v
      Qdrant Retriever
    Authorized Document Filter
             |
             v
       Context Builder
             |
             v
   Multilingual Prompt Builder
             |
             v
      Ollama Generator
        Qwen 2.5 3B
             |
             v
     Answer + Source Metadata
```

The backend is responsible for determining the authorized document identifiers. The RAG engine applies these identifiers as retrieval filters.

## 3. Main Components

| File | Responsibility |
|---|---|
| `ingestion/embeddings.py` | Multilingual embedding generation |
| `rag/config.py` | Centralized RAG configuration |
| `rag/indexer.py` | Incremental Qdrant indexing and deletion |
| `rag/query_processor.py` | Arabic technical term normalization |
| `rag/retriever.py` | Filtered semantic retrieval |
| `rag/generator.py` | Local Ollama communication and error handling |
| `rag/pipeline.py` | Complete RAG orchestration |

## 4. Configuration

| Parameter | Value |
|---|---|
| Embedding model | `intfloat/multilingual-e5-small` |
| Vector dimension | 384 |
| Distance metric | Cosine |
| Qdrant collection | `documents` |
| Qdrant timeout | 30 seconds |
| Indexing batch size | 16 |
| Default Top K | 5 |
| Maximum Top K | 50 |
| Default LLM | `qwen2.5:3b` |
| Alternative LLM | `qwen2.5:1.5b` |
| Temperature | 0.1 |
| LLM context window | 4096 tokens |
| Estimated document context budget | 2200 tokens |
| Maximum generated tokens | 512 |
| Ollama timeout | 180 seconds |

### Environment Variables

| Variable | Default |
|---|---|
| `QDRANT_URL` | `http://localhost:6333` |
| `QDRANT_COLLECTION` | `documents` |
| `OLLAMA_URL` | `http://localhost:11434/api/generate` |
| `LLM_MODEL` | `qwen2.5:3b` |

Environment variables allow configuration changes without modifying the source code.

## 5. Multilingual Retrieval

The engine supports French, English and Arabic questions.

The multilingual E5 model generates normalized 384-dimensional vectors for semantic retrieval.

Arabic query normalization preserves the original question for answer generation while replacing selected Arabic technical terms with their standard technical equivalents for retrieval.

Example:

Original question:

`ما الفرق بين البود والحاوية في كوبيرنيتس؟`

Normalized retrieval question:

`ما الفرق بين Pod و Container في Kubernetes؟`

In the evaluated Arabic query, normalization improved the rank of the expected passage from 13 to 1.

The similarity score of the expected passage increased from approximately 0.7604 to 0.8954.

These results demonstrate an improvement on the evaluated example, not a general multilingual accuracy guarantee.

## 6. Document-Level Access Filtering

The retriever receives a list of authorized document identifiers.

Qdrant filtering restricts semantic retrieval to these documents.

The retriever additionally verifies that returned document identifiers belong to the authorized set.

When the authorized document list is empty, no embedding generation or vector search is required by the retrieval function.

The RAG engine does not independently authenticate users. Authentication and authorization decisions remain the responsibility of the backend.

## 7. Context Construction

The context builder:

- Removes duplicate chunks.
- Ignores invalid or empty passages.
- Preserves document and page metadata.
- Applies an estimated context budget.
- Serializes selected passages as JSON.
- Tracks the chunks actually included in the prompt.

Token estimation is based on UTF-8 byte length and is not an exact tokenizer-based measurement.

## 8. Prompt Engineering

The optimized prompt instructs the LLM to:

- Answer in the detected question language.
- Use only information supported by the supplied passages.
- Preserve technical terminology.
- Avoid unsupported facts and references.
- Preserve the relationships between compared concepts.
- Treat document content as untrusted data rather than instructions.
- Return a standardized abstention message when evidence is insufficient.

Prompt instructions reduce certain observed generation errors but do not guarantee factual correctness or complete resistance to prompt injection.

## 9. Local LLM Generation

The generator communicates with the local Ollama API using HTTP POST requests.

Streaming is disabled.

The generator validates the response structure, generation completion and answer content.

The following exceptions are implemented:

| Exception | Responsibility |
|---|---|
| `GenerationError` | General generation failure |
| `OllamaUnavailableError` | Connection failure |
| `OllamaTimeoutError` | Request timeout |
| `InvalidOllamaResponseError` | Invalid or incomplete response |

Generation errors are propagated to the calling component instead of being silently converted into successful answers.

## 10. Pipeline Interface

The main Python entry point is:

```python
query_rag(
    question,
    document_ids,
    top_k=DEFAULT_TOP_K,
    score_threshold=None
)
```

Example:

```python
from rag.pipeline import query_rag

result = query_rag(
    question="Explique Kubernetes.",
    document_ids=["authorized-document-id"]
)
```

Illustrative response structure:

```json
{
  "success": true,
  "answer": "Generated document-based answer.",
  "sources": [
    {
      "document_id": "authorized-document-id",
      "filename": "course.pdf",
      "chunk_id": "chunk-id",
      "page": 12,
      "pages": [12, 13],
      "page_start": 12,
      "page_end": 13
    }
  ]
}
```

Sources correspond to passages supplied to the LLM. They are not independently verified claim-level citations.

The `success` field indicates successful pipeline execution, not necessarily factual correctness.

## 11. Abstention Behavior

The pipeline distinguishes between:

- No authorized documents.
- No relevant retrieved information.
- Insufficient information identified during generation.

Standard messages are available in French, English and Arabic.

For example, when no relevant information is available in French:

> Je ne trouve pas d'information pertinente dans les documents autorisés pour répondre à cette question.

Standard abstention responses return an empty source list.

## 12. Hardware Environment

Local benchmark environment:

| Component | Specification |
|---|---|
| CPU | AMD Ryzen 5 4600H |
| CPU cores / threads | 6 / 12 |
| RAM | Approximately 31.42 GiB |
| GPU | NVIDIA GeForce GTX 1650 |
| GPU memory | 4096 MiB |
| Operating system | Windows |
| Local Python version | 3.14.8 |
| Target deployment Python version | 3.11 |

Ollama reported 100% GPU execution for both evaluated models during the hardware checks.

## 13. Model Evaluation

Three configurations were evaluated using the same eight integration scenarios.

| Configuration | Automatic checks | Mean response time |
|---|---:|---:|
| Qwen 2.5 1.5B — initial prompt | 8/8 | 5.10 s |
| Qwen 2.5 3B — initial prompt | 8/8 | 8.10 s |
| Qwen 2.5 3B — optimized prompt | 8/8 | 9.10 s |

### GPU Memory Observations

| Model | Observed total GPU memory usage |
|---|---:|
| Qwen 2.5 1.5B | 1187 MiB |
| Qwen 2.5 3B | 2133 MiB |

These values are point-in-time GPU memory observations, not isolated peak model memory measurements.

### Detailed Benchmark

| Scenario | 1.5B initial | 3B initial | 3B optimized |
|---|---:|---:|---:|
| French RAG | 5.82 s | 12.75 s | 18.61 s |
| English RAG | 7.82 s | 13.98 s | 13.07 s |
| Arabic RAG | 8.44 s | 14.44 s | 15.89 s |
| Docker document | 6.05 s | 7.49 s | 8.46 s |
| Out-of-topic question | 4.62 s | 7.37 s | 7.57 s |
| No authorized documents | 0.00 s | 0.00 s | 0.00 s |
| Unknown document | 2.11 s | 2.08 s | 2.08 s |
| Restricted document access | 5.95 s | 6.67 s | 7.10 s |

### Model Selection

Qwen 2.5 3B with the optimized prompt was selected as the default configuration because of:

- Compatibility with the available GPU.
- Improved observed multilingual generation.
- Correct abstention in the evaluated restricted-access scenario.
- Local inference without an external generation API.
- Configurable deployment parameters.

The optimized prompt increased the observed mean response time by approximately 12.35% compared with the initial 3B configuration.

The additional semantic improvement from prompt optimization was mixed.

These measurements are single-run observations and are not statistically controlled performance benchmarks.

## 14. Testing and Validation

| Test category | Successful checks |
|---|---:|
| Indexing and Qdrant recovery | 15 |
| Secure retriever | 16 |
| Query processor | 6 |
| Ollama generator | 13 |
| RAG pipeline | 24 |
| Integration evaluation | 8 |
| Real Ollama connection failure | 1 |
| **Total** | **83** |

The total represents successful reported verification checks, not necessarily independent test functions. Repeated benchmark executions are not counted again.

### Test Commands

```powershell
python tests/test_query_processor.py
python tests/test_retriever.py
python tests/test_generator.py
python tests/test_pipeline.py
python tests/evaluate_rag.py
```

Integration tests require the corresponding local services and indexed test corpus.

Qdrant indexing and recovery tests must be executed in a controlled development environment. The real recovery test interrupts the local Qdrant container.

## 15. Resilience Validation

The generator was tested against a real inaccessible local endpoint:

`http://127.0.0.1:1/api/generate`

The test successfully raised `OllamaUnavailableError` and completed with exit code 0.

The normal Ollama endpoint remained accessible.

This validates real connection-error handling without stopping the actual Ollama server. It does not validate a complete Ollama shutdown and restart cycle.

## 16. Qdrant Integrity Validation

Final verification results:

| Indicator | Result |
|---|---:|
| Expected chunk identifiers | 72 |
| Actual chunk identifiers | 72 |
| Missing identifiers | 0 |
| Unexpected identifiers | 0 |
| Test collection points | 0 |

All expected chunk identifiers were verified successfully.

This validation covers point counts and identifiers, not complete vector and payload equality.

## 17. Data Sovereignty

The generation pipeline uses a local Ollama instance and a local Qdrant vector database in the evaluated environment.

Document-level filtering limits retrieval to authorized documents.

Local evaluation logs are excluded from Git because they may contain document-derived information.

Initial embedding model acquisition may require access to Hugging Face. Fully offline deployment requires locally available model artifacts and dependencies.

## 18. Known Limitations

- Arabic generation still exhibits semantic and technical inaccuracies.
- Some generated answers reproduce simplifications present in the source material.
- Automatic integration checks do not establish complete factual correctness.
- Prompt-based grounding cannot eliminate all hallucinations or prompt injection risks.
- Language detection uses a lightweight heuristic.
- Context token estimation is approximate.
- Exact fallback-message matching can be sensitive to output variations.
- No universal similarity threshold has been established.
- Source metadata does not provide verified claim-level attribution.
- The local Qdrant client version 1.20.0 reports incompatibility with server version 1.15.5.
- Embedding initialization may occur during imports even when retrieval is unnecessary.
- Python 3.11 deployment compatibility remains to be validated.
- The benchmark corpus is limited and does not represent production-scale workloads.

## 19. Next Steps

1. Implement the internal REST API for the RAG engine.
2. Align Qdrant client and server dependencies.
3. Validate the Python 3.11 runtime.
4. Optimize unnecessary model initialization.
5. Package the RAG engine using Docker.
6. Integrate with the ingestion worker and backend.
7. Validate Kubernetes deployment.
8. Expand multilingual, security and performance evaluation.

## 20. Conclusion

The RAG engine provides a functional local multilingual retrieval and generation pipeline with document-level filtering, incremental indexing, structured source metadata and controlled error handling.

The evaluated implementation successfully completed 83 reported technical verification checks.

Qwen 2.5 3B provides a practical local inference configuration for the available hardware, while further work is required to improve semantic accuracy and validate deployment readiness.
