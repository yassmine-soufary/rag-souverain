# RAG Souverain

**Projet 5 — Groupe 2**  
Université Mundiapolis | Cycle ingénieur — Génie informatique, Data & AI  
Module : Cloud Computing et Déploiement des Modèles IA  
Encadrant : Pr. Mohammed AMEKSA — Décembre 2026

![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-API-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-Frontend-20232A?logo=react)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)
![Kubernetes](https://img.shields.io/badge/Kubernetes-Calico-326CE5?logo=kubernetes&logoColor=white)
![GitHub Actions](https://img.shields.io/badge/GitHub_Actions-CI%2FCD-2088FF?logo=githubactions&logoColor=white)

## 1. Présentation

RAG Souverain est une application de recherche documentaire et de génération augmentée par récupération (Retrieval-Augmented Generation). Notre objectif est de permettre l'interrogation de documents privés en français, anglais et arabe, tout en conservant les données et l'inférence dans une infrastructure maîtrisée.

Le système combine un pipeline d'ingestion automatique, une recherche vectorielle multilingue, un modèle de langage local et une application web avec contrôle des autorisations. Les réponses sont accompagnées de sources consultables. Le système prévoit une abstention lorsque les informations disponibles sont insuffisantes, sans garantir une exactitude absolue.

## 2. Équipe et contributions

| Membre | Rôle | Contributions principales |
|---|---|---|
| **Hafsa MOTTAKI — M1** | Data & Ingestion / CI/CD | MinIO, extraction PDF/DOCX/TXT, chunking avancé, ingestion incrémentale, synchronisation REST, révisions et tombstones, tests, Docker, Kubernetes M1, CI globale et CD GHCR |
| **Aya KMAITI — M2** | AI & RAG Engine | Embeddings E5, Qdrant, Ollama, API RAG sécurisée, citations, registre de révisions SQLite, Docker, Kubernetes, CI moteur, benchmarks et Advanced RAG |
| **Yassmine SOUFARY — M3** | Application & Orchestration | React, FastAPI, JWT, RBAC, permissions documentaires, consultation des sources, historique V4, affichage V5, orchestration et intégration Git globale |

## 3. Architecture globale

```mermaid
flowchart LR
    U[Admin / Utilisateurs] <-->|Interface web| F[Frontend React / Nginx]
    F <-->|API REST / JWT| B[Backend FastAPI]
    B --> P[(SQLite permissions)]
    B -->|Import / consultation / suppression| S[(MinIO)]
    S -->|Documents et métadonnées| I[Worker ingestion]
    I -->|Chunks / révisions / suppression| R[RAG Engine]
    B <-->|Question / IDs autorisés / réponse et sources| R
    R <-->|Recherche et indexation| Q[(Qdrant)]
    R <-->|Génération locale| O[Ollama / Qwen2.5:3b]
    R --> T[(SQLite révisions)]
```

Les sept services sont déployés séparément. SQLite et les fichiers JSON sont des stockages embarqués et non des services supplémentaires.

| Service | Technologie | Port interne |
|---|---|---|
| frontend | React, Nginx | 80 |
| backend | FastAPI, JWT, SQLite | 8000 |
| ingestion | Python, PyMuPDF, python-docx | — |
| rag-engine | Python, FastAPI, multilingual-e5-small | 8001 |
| minio | Stockage objet compatible S3 | 9000 |
| qdrant | Base vectorielle, 384 dimensions, Cosine | 6333 / 6334 |
| ollama | Qwen2.5:3b, inférence CPU | 11434 |

### Pipeline documentaire (M1)

- Surveillance de MinIO toutes les 30 secondes ; détection des ajouts, modifications et suppressions.
- Extraction PDF, DOCX et TXT, nettoyage des en-têtes répétitifs et reconstruction des titres PDF.
- Découpage basé sur le tokenizer E5 : 384 tokens maximum, chevauchement de 48 tokens, conservation des métadonnées et des pages.
- État persistant dans `chunks.json`, `manifest.json` et `sync_state.json` ; traitement incrémental sans retraitement inutile.
- Synchronisation révisionnée par API REST, reprise après erreur et réconciliation avec l'inventaire du moteur RAG. Les tombstones permettent de conserver l'état des suppressions confirmées.

### Pipeline RAG (M2)

Le Backend transmet la question et les identifiants documentaires autorisés au moteur. Le modèle `intfloat/multilingual-e5-small` encode la requête et les passages (384 dimensions, préfixes `query:` et `passage:`). Qdrant effectue une recherche filtrée par similarité cosinus (top-k par défaut : 5). Le contexte sélectionné est transmis à Qwen2.5:3b via Ollama. Le moteur construit les citations à partir des passages sélectionnés et vérifie le périmètre documentaire avant le retour au Backend.

Les révisions sont conservées dans SQLite. Les tokens internes distincts séparent les opérations d'ingestion de celles de génération.

| Méthode | Route interne du moteur | Usage |
|---|---|---|
| GET | `/health/live`, `/health/ready` | Probes |
| GET | `/health`, `/health/generation` | Santé interne / modèle |
| POST | `/rag/query` | Recherche et génération |
| PUT | `/internal/documents/{document_id}` | Indexation révisionnée |
| DELETE | `/internal/documents/{document_id}` | Suppression révisionnée |
| GET | `/internal/documents` | Inventaire |

### Application et sécurité (M3)

L'application propose une bibliothèque documentaire, un chat avec citations cliquables et une console d'administration. JWT identifie l'utilisateur, le RBAC distingue administrateur et utilisateur standard, et les permissions individuelles déterminent le périmètre documentaire. Le Backend contrôle également les sources retournées et l'accès direct aux documents. Les droits sont conservés dans SQLite.

| Corpus officiel | Admin | User1 | User2 |
|---|---|---|---|
| 5 documents Cloud communs | Oui | Oui | Oui |
| Projet Atlas | Oui | Oui | Non |
| Projet Nour | Oui | Non | Oui |
| Total accessible | 7 | 6 | 6 |

L'administrateur peut attribuer ou révoquer les droits et supprimer un document lorsque `DOCUMENT_DELETE_ENABLED=true`. L'historique individuel persistant (V4) et l'affichage des noms originaux (V5) complètent l'application.

## 4. Advanced RAG — amélioration expérimentale M2

Les améliorations portent sur le pipeline plutôt que sur le remplacement des modèles E5 et Qwen2.5:3b.

| Version | Amélioration |
|---|---|
| V0 | RAG initial, baseline |
| V1 | Sélection adaptative selon les scores, déduplication et conservation des preuves complémentaires pour les comparaisons |
| V2 | Instructions de génération multilingue FR/EN/AR |
| V3 | Sortie JSON structurée, validation, normalisation des refus et prompt compact |

Les améliorations sont configurables via `ADAPTIVE_CONTEXT`, `MULTILINGUAL_GENERATION_V2` et `RELIABLE_GENERATION_V3`. Elles sont désactivées par défaut dans le code de la contribution M2 ; leur activation doit être vérifiée dans la configuration utilisée. V3 prend la priorité sur le prompt V2.

L'Advanced RAG a été testé dans un environnement Docker isolé, puis intégré au code source collectif via la PR #3. **Cette intégration Git ne constitue pas une validation du nouveau moteur sous Kubernetes.** Les résultats expérimentaux ne sont pas ceux du moteur stable actuellement utilisé dans le déploiement collectif.

## 5. Versions et traçabilité

- Branche finale de livraison : [`main`](https://github.com/yassmine-soufary/rag-souverain/tree/main).
- Branche d'intégration : `feature/global-integration`.
- Tag collectif créé : `rag-souverain-v1.0.0` (son commit cible doit être vérifié avec `git rev-parse rag-souverain-v1.0.0^{commit}`).
- Dernier état de `main` observé le 15 décembre 2026 avant cette actualisation documentaire : `356f132`.

| Référence | Périmètre |
|---|---|
| `49ef962caadfbb1b0d01fd365b7bd46da21b4c32` | Version stable validée sous Docker et Kubernetes, conservée comme secours |
| `e8da6e61d7acc06cb2e64b11542bc488d039f31f` | Intégration M3 V4/V5, PR #2 |
| `d813d1c` | Publication de la documentation et des preuves |
| `2cf6fe3cc593ddf15680c59548e9e5ae6a599969` | Contribution Advanced RAG, évaluée sous Docker isolé |
| `66d8af0` | Fusion Advanced RAG dans l'intégration, PR #3 |
| `2641be8` | Fusion de l'intégration dans main, PR #4 |

### Images applicatives de référence

Registre : `ghcr.io/yassmine-soufary/`. Les digests ci-dessous sont ceux communiqués par l'équipe. Le déploiement de démonstration associe M1/M2 stables et M3 V4/V5 ; il ne faut pas le présenter comme un déploiement de l'Advanced RAG.

| Image | Version déployée / de secours | Digest SHA256 |
|---|---|---|
| rag-ingestion | Stable (déployée) | `227474fe7ee6c0296bcbe41c657df32367907589ce5ac2fb5e138699ff26d843` |
| rag-engine | Stable (déployée) | `9edfae84951b1bda710db57d5e65d90e2d2775a5ed8119a9109a127f0e7cc008` |
| rag-backend | V4/V5 (déployée) | `4b5de691fc5916da1a850891f95c469408ff36435774a2862c1da01f47eda525` |
| rag-frontend | V4/V5 (déployée) | `0c491081d49d5b3ae98b47b438c2fcd541186ca60ab9ef8f5684054c04f625f1` |
| rag-backend | Stable (secours) | `7a57caa3817466c08bfafa763b2fc4325d68c25d1bed90f312dc7b716dc430b4` |
| rag-frontend | Stable (secours) | `dec00cc06fd8eb750280aa419a07c9e98b0934cb2214e041d5fa50703807e41f` |

Les références par digest suivent le format `ghcr.io/yassmine-soufary/<image>@sha256:<digest>`. Vérifier les `imageID` du cluster pour confirmer les binaires réellement exécutés.

Images d'infrastructure :

- `dappros/minio:RELEASE.2025-09-07T16-13-09Z`
- `qdrant/qdrant:v1.15.5`
- `ollama/ollama:0.11.10`

## 6. Installation et déploiement

### Prérequis

Git, Docker Desktop avec Compose, PowerShell, Minikube et kubectl pour Kubernetes. Un accès au dépôt privé et à GHCR peut être nécessaire. La machine de validation possède environ 32 Go de RAM et 12 processeurs logiques (configuration observée, et non minimum garanti). Prévoir l'espace disque pour les modèles, images et volumes. Les téléchargements initiaux peuvent nécessiter Internet ; l'inférence et la vectorisation sont ensuite locales.

### Docker Compose — reconstruction de la version V4/V5

Les commandes ci-dessous reprennent la procédure de reconstruction documentée par l'équipe, dans un **nouveau répertoire de test**, sans modifier le cluster de démonstration.

```powershell
git clone https://github.com/yassmine-soufary/rag-souverain.git
cd rag-souverain
git switch --detach e8da6e61d7acc06cb2e64b11542bc488d039f31f
Copy-Item .env.global.example .env.global.local
```

Configurer `.env.global.local` avec des valeurs fortes et distinctes pour `MINIO_ROOT_USER`, `MINIO_ROOT_PASSWORD`, `JWT_SECRET_KEY`, `SECRET_KEY`, `ADMIN_PASSWORD`, `USER1_PASSWORD`, `USER2_PASSWORD`, `BACKEND_RAG_TOKEN` et `INGESTION_RAG_TOKEN`. Conserver les deux tokens internes distincts. Définir `OLLAMA_IMAGE=ollama/ollama:0.11.10`, `RAG_SYNC_ENABLED=true` et `DOCUMENT_DELETE_ENABLED=false`. Ne pas publier les secrets ni écraser une configuration existante.

```powershell
docker compose --env-file .env.global.local -f compose.global.yaml config --quiet
docker compose --env-file .env.global.local -f compose.global.yaml build
docker compose --env-file .env.global.local -f compose.global.yaml up -d minio qdrant ollama
docker compose --env-file .env.global.local -f compose.global.yaml exec ollama ollama pull qwen2.5:3b
docker compose --env-file .env.global.local -f compose.global.yaml up -d
docker compose --env-file .env.global.local -f compose.global.yaml ps
Invoke-RestMethod http://127.0.0.1:8200/health
```

Pour reproduire exactement les images validées, utiliser un override Compose local avec les quatre références GHCR par digest, vérifier `config --images`, puis démarrer avec `up -d --no-build`. Une reconstruction depuis les sources ne garantit pas des digests identiques.

| Accès local | Adresse |
|---|---|
| Frontend | http://127.0.0.1:5173 |
| Backend | http://127.0.0.1:8200 |
| MinIO API | http://127.0.0.1:9200 |
| Console MinIO | http://127.0.0.1:9201 |

Importer le corpus depuis l'interface Admin, puis appliquer les permissions documentaires. Les images ne contiennent pas les données persistantes du groupe. Qdrant et Ollama ne sont pas directement exposés dans le Compose de référence.

### Kubernetes avec Calico

Le cluster de référence utilise Minikube (`rag-global-k8s`), Kubernetes 1.37, containerd, Calico et le namespace `rag-souverain`. Les manifests se trouvent dans `k8s/` et les politiques réseau dans `k8s/integration/network-policies.yaml`.

Pour une installation neuve, suivre les guides techniques du dépôt : préparer le cluster Calico, les Secrets, les ConfigMaps, les images locales correspondant aux manifests et le modèle Ollama. Vérifier le contexte cible et le script `scripts/setup-k8s-secrets.ps1` avant utilisation. Activer la synchronisation RAG et confirmer les images et ports effectifs. Ne pas réappliquer les manifests en bloc sur le cluster de démonstration.

Vérifications non destructives :

```powershell
kubectl --context rag-global-k8s -n rag-souverain get pods
kubectl --context rag-global-k8s -n rag-souverain get svc
kubectl --context rag-global-k8s -n rag-souverain get pvc
kubectl --context rag-global-k8s -n rag-souverain get networkpolicies
kubectl --context rag-global-k8s -n rag-souverain get deployments -o custom-columns="NAME:.metadata.name,IMAGE:.spec.template.spec.containers[*].image"
kubectl --context rag-global-k8s -n rag-souverain get pods -o custom-columns="POD:.metadata.name,IMAGE_ID:.status.containerStatuses[*].imageID"
```

Accès par port-forward (deux terminaux, si les ports sont libres) :

```powershell
kubectl --context rag-global-k8s -n rag-souverain port-forward --address 127.0.0.1 svc/backend 8200:8000
kubectl --context rag-global-k8s -n rag-souverain port-forward --address 127.0.0.1 svc/frontend 5173:80
```

## 7. Persistance et sécurité réseau

| Données | Volume Compose | PVC Kubernetes | Capacité demandée |
|---|---|---|---|
| MinIO | minio_data | minio-pvc | 5 Gio |
| Ingestion | ingestion_data | ingestion-pvc | 2 Gio |
| Qdrant | qdrant_data | qdrant-pvc | 5 Gio |
| Ollama | ollama_data | ollama-pvc | 10 Gio |
| Révisions RAG | rag_state | rag-state-pvc | 1 Gio |
| Backend | permissions_data | permissions-pvc | 1 Gio |
| **Total** | **6 volumes** | **6 PVC** | **24 Gio** |

Le Backend conserve les données SQLite dans `/app/data`, notamment `permissions.sqlite3`. Les quatre NetworkPolicies Calico restreignent les flux entrants suivants :

| Destination | Origines autorisées | Ports TCP |
|---|---|---|
| MinIO | Backend, ingestion | 9000 |
| RAG Engine | Backend, ingestion | 8001 |
| Qdrant | RAG Engine | 6333, 6334 |
| Ollama | RAG Engine | 11434 |

Ces politiques complètent les tokens internes et les permissions applicatives. Elles ne couvrent pas tous les flux sortants et ne constituent pas un audit exhaustif. La suppression physique est désactivée par défaut ; son activation pour la démonstration reste réservée à Admin et doit être contrôlée.

## 8. CI/CD et tests automatisés

```mermaid
flowchart LR
    A[Push GitHub] --> B[Global CI]
    A --> C[Global RAG CI]
    B --> D{Deux CI réussies sur le même SHA}
    C --> D
    D -->|Oui| E[Build et publication GHCR : 4 images]
    D -->|Non| F[Publication bloquée]
    E --> G[Déploiement contrôlé Docker / Kubernetes]
```

La CI vérifie les composants, exécute les tests et construit les images. La CD vérifie la réussite des deux CI sur le même commit, puis publie quatre images sur GHCR avec des tags liés au SHA Git et des digests. Il s'agit d'une livraison continue : le déploiement final sur Kubernetes est réalisé séparément.

| Workflow stable (`49ef962`) | Résultat | Durée |
|---|---|---|
| Global CI #12 | Succès | 2 min 27 s |
| Global RAG CI #11 | Succès | 5 min 00 s |
| Global CD #7 | 5/5 jobs, 4/4 images publiées | 8 min 08 s |

Les tests M1 couvrent le traitement incrémental, les échanges REST, la reprise après erreur et les suppressions. La campagne M2 initiale compte 238 tests réussis et 1 ignoré ; la campagne Advanced RAG compte 307 réussis et 1 ignoré. Ces campagnes se recouvrent et ne doivent pas être additionnées. La PR finale #4 a été fusionnée après 30 checks réussis, selon le compte rendu M3. Les résultats de CI ne remplacent pas les validations en environnement d'exécution.

## 9. Résultats expérimentaux

### Validation collective

| Indicateur | Résultat rapporté |
|---|---|
| Services / pods applicatifs | 7/7 |
| Volumes Compose / PVC Kubernetes | 6/6 |
| Assertions réseau Calico (stable) | 19/19 (7 autorisations, 12 refus) |
| Corpus officiel | 7 documents, 74 chunks, 74 vecteurs |
| Suppression synchronisée Docker | 8 → 7 documents ; 87 → 74 chunks et vecteurs |
| Vecteurs résiduels du PDF supprimé | 0 |
| Tombstone M1 après redémarrage | deleted, revision 2, confirmed_revision 2 |
| Persistance Kubernetes | Validée après recréation des 7 pods |
| Permissions après redémarrage | 5 documents communs ; Atlas pour User1 ; Nour pour User2 |
| Historique V4 et noms V5 | Validation fonctionnelle rapportée |
| Preuves documentaires | 15 fichiers collectés ; 14 empreintes vérifiées par M2 |

Le corpus Cloud initial comprend 72 chunks. Les documents synthétiques Atlas et Nour ajoutent deux chunks pour tester l'isolation. Un PDF temporaire de 13 chunks a servi au test de suppression. Le PDF Kubernetes est passé de 70 à 61 chunks après optimisation (38 en-têtes répétitifs détectés, 3 titres reconstruits).

Le benchmark initial compte 10/12 réponses fonctionnellement acceptées sous Docker (83,33 %, avec réserves), avec une latence moyenne de 41,86 s sur cinq mesures. Sous Kubernetes, 11/12 réponses ont été acceptées et la latence moyenne rapportée est de 45,51 s. Les conditions n'étant pas strictement identiques, ces chiffres ne permettent pas d'attribuer une amélioration de qualité à Kubernetes.

### Advanced RAG — benchmark Docker isolé

Après une campagne expérimentale initiale de 40 questions, M2 a évalué V0 et V3 finale sur le corpus officiel de 7 documents / 74 chunks, avec 30 nouvelles questions (25 avec réponse, 3 hors corpus, 2 ambiguës), soit 60 exécutions comparatives.

| Indicateur | V0 | Advanced RAG final |
|---|---:|---:|
| Recall@5 | 96 % | 96 % |
| Context Recall | 96 % | 92 % |
| Context Precision | 22,4 % | 77,2 % |
| Précision des citations selon les références | 22,61 % | 77,20 % |
| Conformité automatique | 86,67 % | 93,33 % |
| Nombre moyen de sources | 3,83 | 1,43 |
| Faux refus sur le benchmark | 2/25 | 0/25 |
| Refus hors corpus | 3/3 | 3/3 |
| Latence médiane | 74,728 s | 18,798 s |
| Latence moyenne | 80,120 s | 30,080 s |
| Latence P95 | 115,132 s | 101,212 s |

La précision du contexte augmente de 54,8 points et la latence médiane diminue d'environ 74,8 %. Le Context Recall baisse néanmoins de 4 points. La conformité automatique ne remplace pas une revue humaine complète. Des faux refus supplémentaires sur des comparaisons, deux erreurs factuelles et des imperfections linguistiques ont été signalés. Ces résultats ne sont pas généralisables à tous les corpus.

## 10. Limites et perspectives

- Latence CPU élevée sur certaines requêtes complexes, qualité multilingue inégale et sensibilité aux acronymes.
- Citations traçables mais ne justifiant pas systématiquement chaque affirmation ; risque d'hallucinations et de faux refus.
- Corpus et échantillons d'évaluation limités ; revue humaine complète, recherche hybride et reranking à approfondir.
- Advanced RAG intégré aux sources, mais validation de son déploiement Kubernetes encore à effectuer.
- Cluster mono-nœud et stockage local ; absence de benchmark de charge approfondi, de haute disponibilité et d'audit de sécurité exhaustif. Renforcer TLS, politiques egress, audit, supervision et sauvegardes.
- Vérifier notamment la protection des contenus historiques après révocation des accès.

## 11. Documentation, preuves et maintenance

Consulter les guides techniques M1, M2 et M3, les manifests `k8s/`, les workflows `.github/workflows/`, les résultats de benchmark et les preuves de déploiement versionnées dans le dépôt. Le rapport collectif en français est remis séparément à l'encadrant.

Conserver les références stables et les six volumes. Un retour aux anciennes images ne restaure pas automatiquement le schéma SQLite : prévoir une sauvegarde cohérente avant toute migration. Ne pas utiliser `docker compose down -v`, `docker volume prune`, `kubectl delete pvc` ni un force-push pour actualiser la documentation ou la livraison. Ne pas redéployer le cluster uniquement pour modifier ce README.

Le dépôt et les packages privés doivent être accessibles à l'enseignant ou aux personnes autorisées à reproduire le projet.
