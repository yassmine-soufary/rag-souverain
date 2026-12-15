

\# Member 1 - Global Kubernetes Ingestion



\## Reference versions



\- Member 1 source tag: ingestion-rag-sync-v2

\- Member 1 source commit: 007a72f

\- M1-M2 validation documentation: 4d65e13

\- Global integration base: 7d02598



\## Kubernetes manifests



\- k8s/ingestion.yaml: Deployment and PVC.

\- k8s/ingestion-configmap.yaml: ingestion configuration.



The original standalone manifests remain available

in the feature/ingestion-rag-sync branch.



\## Integration configuration



| Parameter | Value |

|---|---|

| Namespace | rag-souverain |

| Deployment | ingestion |

| Pod label | app: rag-ingestion |

| Replicas | 1 |

| Deployment strategy | Recreate |

| Docker image | rag-ingestion:integration |

| Image pull policy | Never |

| ConfigMap | ingestion-config |

| Secret | ingestion-secret |

| PVC | ingestion-pvc |

| Storage capacity | 2Gi |

| Storage class | standard |

| Mount path | /app/data/processed |

| MinIO endpoint | minio:9000 |

| MinIO bucket | documents |

| RAG Engine URL | http://rag-engine:8001 |

| Embedding model | intfloat/multilingual-e5-small |

| Maximum chunk tokens | 384 |

| Chunk overlap | 48 |

| Minimum chunk tokens | 32 |

| Ingestion interval | 30 seconds |

| REST timeout | 180 seconds |

| Reconciliation interval | 300 seconds |

| RAG synchronization | Disabled by default |



\## Required secret



The ingestion-secret must contain:



\- MINIO\_ROOT\_USER

\- MINIO\_ROOT\_PASSWORD

\- RAG\_INTERNAL\_TOKEN



MinIO credentials must match the credentials used

by the backend and MinIO deployment.



RAG\_INTERNAL\_TOKEN must match RAG\_INGESTION\_TOKEN

on the RAG Engine.



No actual credentials must be committed.



\## Network policies



Member 3 must allow pods with the following label:



app: rag-ingestion



Required connections:



\- MinIO: TCP 9000

\- RAG Engine: TCP 8001



The original ingestion deployment selector is preserved.



\## Image preparation



From the repository root:



docker build -t rag-ingestion:integration ./ingestion



minikube image load rag-ingestion:integration



The image must include the validated REST synchronization

code from Member 1.



\## Validation performed



The following command was executed successfully:



minikube kubectl -- apply --dry-run=client --validate=strict -f k8s/ingestion-configmap.yaml -f k8s/ingestion.yaml



Results:



\- ConfigMap: created (dry run).

\- PVC: unchanged (dry run).

\- Deployment: configured (dry run).

\- No validation errors.



This validation did not modify the existing cluster.



\## Coordinated deployment prerequisites



\- Build and load the updated ingestion image.

\- Configure compatible integration secrets.

\- Start MinIO with the required bucket available.

\- Deploy the RAG Engine and its dependencies.

\- Adapt network policies to the ingestion pod label.

\- Verify persistent storage compatibility.

\- Use an isolated environment for integration testing.



Do not delete existing persistent volumes.



\## Synchronization activation



Synchronization is disabled by default.



After validating service readiness and credentials,

enable RAG\_SYNC\_ENABLED in ingestion-config and restart

the ingestion deployment in the coordinated test environment.



A single ingestion worker must be maintained.



The persistent synchronization state and RAG revision

registry must remain consistent.



\## Validation status



\- Original standalone ingestion deployment: validated.

\- Local M1-M2 REST integration: validated.

\- Cloud Computing corpus: 5 documents and 72 chunks.

\- Global ingestion manifests: client dry-run validated.

\- Updated Docker image build: pending.

\- Global Kubernetes runtime validation: pending.

\- End-to-end M1-M2-M3 validation: pending.



