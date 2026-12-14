

\# Member 1 - Ingestion and RAG Integration Validation



\## 1. Project Information



\- Project: RAG Souverain

\- Module: Cloud Computing et Deploiement des Modeles IA

\- Member 1: Hafsa Mottaki

\- Responsibility: Document storage, extraction, chunking,

&#x20; automatic ingestion and RAG synchronization.

\- Validation date: December 14, 2026.



\## 2. Validated Versions



| Component | Branch | Commit |

|---|---|---|

| Member 1 | feature/ingestion-rag-sync | 007a72f |

| Member 2 | feature/rag-engine | 2ba326b |



Member 1 reference tag: ingestion-rag-sync-v2.



The integration tests were performed in isolated Git worktrees

and dedicated test environments without modifying the original

document corpus.



\## 3. Integration Architecture



Documents (PDF, DOCX, TXT)

&#x20;   -> MinIO

&#x20;   -> Structured extraction

&#x20;   -> Token-based chunking

&#x20;   -> Incremental ingestion

&#x20;   -> REST synchronization

&#x20;   -> RAG Engine

&#x20;   -> E5 multilingual embeddings

&#x20;   -> Qdrant

&#x20;   -> Ollama / Qwen2.5:3b



SQLite is used by the RAG Engine to maintain document

revisions and deletion tombstones.



\## 4. Ingestion Configuration



| Parameter | Value |

|---|---|

| Embedding model | intfloat/multilingual-e5-small |

| Maximum chunk size | 384 tokens |

| Chunk overlap | 48 tokens |

| Minimum chunk size | 32 tokens |

| Ingestion interval | 30 seconds |

| Reconciliation interval | 300 seconds |

| REST timeout | 180 seconds |

| Embedding dimension | 384 |



The ingestion worker uses incremental processing to avoid

unnecessary extraction and indexing of unchanged documents.



\## 5. Individual Validation



The following Member 1 functionalities were implemented

and tested:



\- MinIO document storage.

\- PDF, DOCX and TXT extraction.

\- Structured PDF extraction and layout cleaning.

\- Token-based chunking.

\- Small chunk optimization.

\- Multi-page metadata preservation.

\- Incremental document processing.

\- Automatic ingestion worker.

\- Persistent local processing state.

\- Docker containerization.

\- Standalone Kubernetes deployment with PVCs.

\- Persistence after Kubernetes pod restarts.

\- REST synchronization with the RAG Engine.

\- Revision management and automatic reconciliation.



The Member 1 synchronization test suite passed 62 tests

before the real M1-M2 integration.



\## 6. Isolated Integration Environment



Dedicated services were used to protect the original

environment.



| Component | Configuration |

|---|---|

| MinIO | 127.0.0.1:29000 |

| Bucket | documents-integration |

| RAG Engine | 127.0.0.1:8001 |

| Qdrant | 127.0.0.1:6333 |

| Collection | documents\_m1\_m2\_integration |

| Ollama | 127.0.0.1:11434 |

| LLM | qwen2.5:3b |



The original MinIO bucket and original ingestion

deployment were preserved.



No real credentials are included in this documentation.



\## 7. Document Lifecycle Validation



A temporary fictional document named Project Atlas

was used to validate synchronization and failure recovery.



| Revision | Scenario | Result |

|---|---|---|

| 1 | Initial document indexing | Passed |

| 2 | Document modification | Passed |

| 3 | Document deletion | Passed |

| 4 | Document recreation | Passed |

| 5 | Pending revision and API recovery | Passed |

| 6 | Missing vector reconciliation | Passed |

| 7 | Final document deletion | Passed |



The document budget was changed from 75000 to 120000

and finally to 150000 dirhams.



The updated values were verified in Qdrant and through

actual RAG generation.



\## 8. Failure Recovery



\### 8.1 RAG Engine Unavailability



The RAG Engine was stopped while a document revision

remained unconfirmed.



Observed local state:



\- Revision: 5

\- Confirmed revision: 4



The restarted ingestion worker preserved the pending state

and continued retrying while the API was unavailable.



At least five retry attempts were observed.



After restarting the RAG Engine, the worker automatically

synchronized the pending revision without requiring

another worker restart.



Final state:



\- Revision: 5

\- Confirmed revision: 5

\- Pending operations: 0

\- Failed operations: 0

\- SQLite revision: 5

\- Qdrant points: 1



The original timing of the document update and API outage

was not fully controlled. This test primarily validates

persistent pending-state recovery and automatic retry.



\### 8.2 MinIO Unavailability



The isolated MinIO container was stopped.



The ingestion worker detected the connection failure

and produced INGEST RETRY messages.



The following data remained unchanged:



\- Local chunks.

\- Document revision.

\- Confirmed revision.

\- Document fingerprint.

\- Qdrant vector count.



After restarting MinIO, the health endpoint returned

HTTP 200 and the original test document remained available.



The document state and vector count remained unchanged.



Explicit post-restart worker logs should also be retained

to complete the recovery evidence.



\### 8.3 Automatic Qdrant Reconciliation



One vector was deliberately removed from the isolated

Qdrant collection.



Observed results:



\- Initial vector count: 1

\- Vector count after deletion: 0

\- Automatic repair detected: 1

\- Final vector count: 1

\- New revision: 6

\- Confirmed revision: 6

\- Pending operations: 0

\- Failed operations: 0



The original chunk identifier and fingerprint were preserved.



No manual reindexing or worker restart was required.



\## 9. Cloud Computing Corpus Validation



The original five documents were copied into the isolated

integration bucket.



SHA-256 content integrity and document metadata were

verified for all five documents.



| Document | Chunks |

|---|---:|

| S05 Cours Introduction Kubernetes.pdf | 61 |

| test\_docker.docx | 5 |

| integration\_advanced\_rag.txt | 4 |

| test\_kubernetes.txt | 1 |

| test\_cloud\_automation.txt | 1 |

| Total | 72 |



After removing the temporary Atlas document:



\- Active MinIO documents: 5

\- Local chunks: 72

\- Qdrant vectors: 72

\- Indexed Cloud documents: 5

\- Unconfirmed revisions: 0



The original and integrated chunk datasets were compared.



Results:



\- Identical chunk identifiers: True

\- Identical chunk contents: True

\- Identical chunk metadata: True



This confirms that the original ingestion results were

preserved during integration.



\## 10. Source Traceability



The RAG Engine successfully returned:



\- Document identifier.

\- Original filename.

\- Chunk identifier.

\- PDF page number.

\- Page range.

\- Vector similarity score.



A merged chunk containing information about persistent

storage preserved its original page range:



\- Pages: \[57, 58]

\- Page start: 57

\- Page end: 58

\- Token count: 98

\- Original chunks merged: 2



This validates the transmission of multi-page metadata

from the ingestion pipeline to the RAG response.



Selected source chunks were inspected manually.

A complete citation audit was not performed.



\## 11. Functional RAG Evaluation



Nine questions were evaluated using the Cloud Computing

corpus with top\_k set to 5.



| Question | Duration | Evaluation |

|---|---:|---|

| Kubernetes definition | 62.16 s | Correct |

| Pod definition | 58.04 s | Acceptable |

| Docker image vs container | 46.43 s | Acceptable |

| PersistentVolumeClaim | 52.07 s | Acceptable |

| Deployment | 32.84 s | Correct |

| Kubernetes Service | 30.62 s | Correct |

| Cloud Automation | 54.53 s | Acceptable |

| Kubernetes in Arabic | 111.17 s | Partial |

| Out-of-corpus question | 37.11 s | Correct refusal |



Eight results were considered acceptable and one

partially successful.



This is a small qualitative evaluation and should not

be interpreted as a general accuracy measurement.



Performance observations:



\- Mean response time: 53.89 seconds.

\- Minimum response time: 30.62 seconds.

\- Maximum response time: 111.17 seconds.



These measurements include the complete RAG API request,

not only LLM generation time.



A final Cloud Computing query after removing Atlas

also succeeded in 54.63 seconds.



\## 12. Security and Document Scope



The following scenarios were tested:



| Scenario | Result |

|---|---|

| Backend token used for RAG query | Passed |

| Ingestion token used for RAG query | HTTP 403 |

| Empty authorized document list | Correct abstention |

| Unknown document identifier | Correct abstention |

| Out-of-corpus question | Correct abstention |

| Query targeting deleted Atlas document | Correct abstention |



These tests validate selected internal REST permissions

and document scope restrictions.



Complete end-user authentication, ownership verification

and immediate revocation require Member 3 integration.



\## 13. Final Corpus State



The fictional Atlas document was removed from MinIO.



Its local chunks and Qdrant vector were automatically

deleted.



The SQLite registry retained its deletion tombstone:



\- Revision: 7

\- Status: deleted

\- Chunk count: 0



A query explicitly targeting the deleted document

returned no information and no sources.



The final active corpus contains only the five original

Cloud Computing documents and their 72 chunks.



\## 14. Observed Limitations



\- Some unnecessary line breaks remain in extracted PDFs.

\- Some reconstructed section titles require improvement.

\- Local RAG response latency remains relatively high.

\- Arabic technical terminology requires improvement.

\- The evaluation corpus is limited to five documents.

\- Source relevance was not evaluated exhaustively.

\- Failure during an actual Qdrant write was not tested.

\- Distributed transaction guarantees were not evaluated.



The Arabic query retrieved relevant French sources,

but the LLM mistranslated some technical terms.



Preserving technical English terminology in multilingual

generation may improve response quality.



\## 15. Global Integration Status



The local M1-M2 integration is validated for the tested

scenarios.



The global integration branch contains identical

ingestion source files at the time of inspection.



However, the original Member 1 commit is not an ancestor

of the inspected global branch.



The individual Member 1 branch and reference tag are

preserved for contribution tracking.



Remaining coordinated work:



\- Validate the latest Member 2 Docker version.

\- Integrate Member 3 backend and frontend.

\- Validate user-level authorization and revocation.

\- Validate the complete Docker Compose architecture.

\- Complete the global Kubernetes manifests.

\- Test global deployment and persistent volumes.

\- Prepare the final project report and presentation.



\## 16. Conclusion



The Member 1 ingestion pipeline successfully communicates

with the Member 2 RAG Engine.



Document lifecycle management, persistent revisions,

automatic synchronization, failure recovery and vector

reconciliation were validated in an isolated environment.



The original Cloud Computing corpus was integrated

without changing its 72 chunk identifiers, contents

or metadata.



The next step is coordinated end-to-end validation

of the three project components.



