# RAG Souverain — Projet 5

**Cloud Computing et Déploiement des Modèles IA · Université Mundiapolis · Équipe 3**

Système de recherche documentaire et de génération augmentée par récupération (RAG), reposant sur des modèles locaux et une infrastructure auto-hébergée. L'application permet d'importer, d'administrer et d'interroger des documents en respectant les autorisations de chaque utilisateur.

## Équipe et contributions

| Membre | Responsabilité |
|---|---|
| Hafsa Mottaki (M1) | Ingestion, extraction, segmentation, synchronisation et CI/CD |
| Aya Kmaiti (M2) | Embeddings, recherche vectorielle, génération RAG et évaluation |
| Yassmine Soufary (M3) | Application React/FastAPI, authentification, permissions, intégration et orchestration globale |

## Architecture

```mermaid
flowchart LR
  U[Utilisateur] --> F[React / Nginx]
  F --> B[FastAPI]
  B --> M[(MinIO)]
  B --> P[(SQLite permissions et historique)]
  B -->|IDs autorisés / REST| R[RAG Engine]
  M --> I[Ingestion]
  I -->|Synchronisation REST| R
  R --> Q[(Qdrant)]
  R --> O[Ollama / Qwen2.5:3b]
  R --> S[(SQLite révisions)]
```

| Service | Technologie | Port interne |
|---|---|---:|
| frontend | React, Nginx | 80 |
| backend | FastAPI, JWT, SQLite | 8000 |
| ingestion | Worker Python | — |
| rag-engine | Python, multilingual-e5-small | 8001 |
| minio | Stockage objet compatible S3 | 9000 |
| qdrant | Base vectorielle, dimension 384, distance Cosine | 6333 / 6334 |
| ollama | Qwen2.5:3b, inférence CPU | 11434 |

L'interface communique exclusivement avec le backend. Les droits sont contrôlés côté serveur avant la recherche RAG et la consultation des sources. Les identifiants techniques de stockage restent distincts des noms présentés à l'utilisateur.

## Fonctionnalités

- Authentification JWT, comptes admin, user1 et user2.
- Importation PDF, DOCX et TXT, bibliothèque documentaire et chat avec citations.
- Administration des droits, partage et révocation des accès.
- Consultation sécurisée des documents et des pages PDF.
- Suppression documentaire réservée à l'administrateur, activable par configuration ; propagation vers MinIO, ingestion et Qdrant.
- Historique individuel persistant des conversations (V4) et amélioration de l'affichage des noms documentaires (V5), intégrés par la PR #2.
- Déploiement Docker Compose et Kubernetes avec restrictions réseau Calico.

## Version de livraison et traçabilité

- Branche d'intégration : `feature/global-integration`.
- Commit applicatif intégré V4/V5 : `e8da6e61d7acc06cb2e64b11542bc488d039f31f`.
- Version stable de secours : `49ef962caadfbb1b0d01fd365b7bd46da21b4c32`.
- Le déploiement final communiqué par l'équipe associe M1/M2 stables et M3 V4/V5. Le commit source ne suffit pas à identifier les binaires déployés : voir les références ci-dessous.

### Images applicatives

Registre : `ghcr.io/yassmine-soufary/`.

| Composant | Version de référence | Digest SHA256 confirmé pour la version stable |
|---|---|---|
| rag-ingestion | 49ef962 | `227474fe7ee6c0296bcbe41c657df32367907589ce5ac2fb5e138699ff26d843` |
| rag-engine | 49ef962 | `9edfae84951b1bda710db57d5e65d90e2d2775a5ed8119a9109a127f0e7cc008` |
| rag-backend | 49ef962 (secours) | `7a57caa3817466c08bfafa763b2fc4325d68c25d1bed90f312dc7b716dc430b4` |
| rag-frontend | 49ef962 (secours) | `dec00cc06fd8eb750280aa419a07c9e98b0934cb2214e041d5fa50703807e41f` |

**Traçabilité finale à compléter avec les preuves de la machine de soutenance :** références et digests exacts du backend et du frontend V4/V5, et confirmation des imageID des quatre images en cours d'exécution. Ne pas utiliser les digests M3 stables comme s'ils identifiaient V4/V5.

Images d'infrastructure : `dappros/minio:RELEASE.2025-09-07T16-13-09Z`, `qdrant/qdrant:v1.15.5`, `ollama/ollama:0.11.10`.

## Prérequis

Git, Docker Desktop avec Compose, PowerShell, Minikube et kubectl pour Kubernetes. Accès autorisé au dépôt et à GHCR si privés. La machine de validation dispose d'environ 32 Go de RAM et 12 processeurs logiques ; ce n'est pas une exigence minimale mesurée. Prévoir l'espace nécessaire aux images, modèles et volumes. Les modèles doivent être disponibles localement pour l'exécution hors ligne.

## Reproduction avec Docker Compose

Les commandes suivantes décrivent une reconstruction depuis le code intégré sur une machine de test ; elles ne remplacent pas la procédure de reproduction exacte par digests de la machine de soutenance. Ne pas les exécuter sur l'environnement validé uniquement pour mettre à jour ce README.

```powershell
git clone https://github.com/yassmine-soufary/rag-souverain.git
cd rag-souverain
git switch --detach e8da6e61d7acc06cb2e64b11542bc488d039f31f
Copy-Item .env.global.example .env.global.local
```

Configurer `.env.global.local` avec des valeurs fortes et distinctes, sans publier les secrets : `MINIO_ROOT_USER`, `MINIO_ROOT_PASSWORD`, `JWT_SECRET_KEY`, `SECRET_KEY`, `ADMIN_PASSWORD`, `USER1_PASSWORD`, `USER2_PASSWORD`, `BACKEND_RAG_TOKEN`, `INGESTION_RAG_TOKEN`. Les deux tokens internes doivent rester distincts. Conserver `OLLAMA_IMAGE=ollama/ollama:0.11.10`, définir `RAG_SYNC_ENABLED=true` pour la synchronisation globale et garder `DOCUMENT_DELETE_ENABLED=false` hors des tests dédiés. Ne jamais écraser un fichier d'environnement existant ni le commiter.

```powershell
docker compose --env-file .env.global.local -f compose.global.yaml config --quiet
docker compose --env-file .env.global.local -f compose.global.yaml build
docker compose --env-file .env.global.local -f compose.global.yaml up -d minio qdrant ollama
docker compose --env-file .env.global.local -f compose.global.yaml exec ollama ollama pull qwen2.5:3b
docker compose --env-file .env.global.local -f compose.global.yaml up -d
docker compose --env-file .env.global.local -f compose.global.yaml ps
Invoke-RestMethod http://127.0.0.1:8200/health
```

Le téléchargement initial du modèle et la construction peuvent nécessiter Internet. Pour reproduire le déploiement GHCR, utiliser un fichier d'override local avec les quatre références d'images validées par digest, puis vérifier `config --images` avant `up -d --no-build`. Ne pas utiliser de tags ambigus pour remplacer des images de référence. Voir [intégration globale](docs/global-integration.md) et [installation Ollama](docs/ollama-setup.md).

Accès locaux : interface `http://127.0.0.1:5173`, backend `http://127.0.0.1:8200`, MinIO `http://127.0.0.1:9200` et console `http://127.0.0.1:9201`. Qdrant et Ollama ne sont pas exposés directement dans Compose. Importer le corpus et appliquer les permissions via Admin ; les images ne contiennent pas les données persistantes du groupe.

## Kubernetes avec Calico

Les manifestes sont dans `k8s/` et les politiques réseau dans `k8s/integration/network-policies.yaml`. Le profil de référence est `rag-global-k8s`, le namespace `rag-souverain`. Le cluster de validation utilise Minikube, Calico, un stockage local et six PVC RWO.

Pour une installation neuve, suivre [intégration Kubernetes ingestion](docs/ingestion-k8s-integration.md), [déploiement Kubernetes RAG](docs/rag-kubernetes-deployment.md) et [intégration globale](docs/global-integration.md). Préparer le cluster Calico, les secrets, les images locales correspondant aux manifestes, le modèle Ollama et les ConfigMaps avant le démarrage. Vérifier le contenu de `scripts/setup-k8s-secrets.ps1` et son contexte cible avant de l'utiliser. Les manifestes initiaux peuvent différer des réglages effectifs : notamment activer `RAG_SYNC_ENABLED` pour l'intégration et confirmer les images et ports. Ne pas réappliquer en bloc les manifestes sur le cluster final.

Commandes de vérification non destructives sur le cluster de référence :

```powershell
kubectl --context rag-global-k8s -n rag-souverain get pods
kubectl --context rag-global-k8s -n rag-souverain get pvc
kubectl --context rag-global-k8s -n rag-souverain get networkpolicies
kubectl --context rag-global-k8s -n rag-souverain get deployments -o custom-columns="NAME:.metadata.name,IMAGE:.spec.template.spec.containers[*].image"
kubectl --context rag-global-k8s -n rag-souverain get pods -o custom-columns="POD:.metadata.name,IMAGE_ID:.status.containerStatuses[*].imageID"
```

Accès par port-forward (terminaux séparés, uniquement si les ports sont libres et le service correspondant n'est pas déjà exposé) :

```powershell
kubectl --context rag-global-k8s -n rag-souverain port-forward --address 127.0.0.1 svc/backend 8200:8000
kubectl --context rag-global-k8s -n rag-souverain port-forward --address 127.0.0.1 svc/frontend 5173:80
```

### Persistance et sécurité

| Données | Volume Compose | PVC Kubernetes |
|---|---|---|
| MinIO | minio_data | minio-pvc |
| Ingestion | ingestion_data | ingestion-pvc |
| Qdrant | qdrant_data | qdrant-pvc |
| Ollama | ollama_data | ollama-pvc |
| Révisions RAG | rag_state | rag-state-pvc |
| Backend | permissions_data | permissions-pvc |

La base des permissions est `/app/data/permissions.sqlite3`. Le répertoire backend `/app/data` est monté en stockage persistant. Les politiques Calico limitent les flux entrants vers MinIO, RAG Engine, Qdrant et Ollama ; elles ne constituent pas un audit exhaustif ni une isolation egress complète. La suppression est désactivée par défaut dans les fichiers versionnés ; la configuration finale de démonstration signalée par l'équipe l'active (`true`). Ne pas supprimer les volumes ou PVC lors d'une mise à jour.

## CI/CD et tests

Workflows : [Global CI](.github/workflows/global-ci.yml), [Global RAG CI](.github/workflows/global-rag-ci.yml), [Global CD](.github/workflows/global-cd.yml), [validation Kubernetes](.github/workflows/kubernetes-validation.yml), ainsi que `ci.yml` et `cd.yml`.

Sur le commit stable 49ef962, les exécutions globales #12 (CI), #11 (RAG CI) et #7 (CD) ont réussi ; quatre images GHCR ont été publiées. Ces numéros désignent la validation stable, pas les exécutions V4/V5. Consulter les résultats Actions du commit intégré pour la traçabilité finale.

## Évaluation et résultats

Résultats communiqués par l'équipe sur l'environnement collectif :

| Indicateur | Résultat |
|---|---|
| Services / pods | 7/7 |
| PVC conservés | 6/6 |
| Assertions réseau Calico (validation stable) | 19/19 |
| Corpus officiel | 7 documents, 74 chunks, 74 vecteurs |
| Suppression synchronisée (test stable Docker) | 8 → 7 documents, 87 → 74 vecteurs, aucun vecteur résiduel du document supprimé |
| Benchmark RAG stable (Admin) | 10/12, soit 83,33 %, avec réserves qualitatives |
| Latence moyenne stable | 41,86 s sur 5 mesures |
| Permissions après redémarrage | User1 : Atlas, User2 : Nour, 5 documents communs |
| Historique V4/V5 | Persistance et validation fonctionnelle finales confirmées par l'équipe |

Protocole : questions FR/EN/AR, comparaison des réponses aux documents, contrôle des citations, abstention hors corpus, tests d'accès croisés, révocation/restauration, suppression d'un document temporaire et contrôle de persistance après redémarrage. Les captures et logs de la machine de soutenance complètent les résultats. Le benchmark n'est pas une mesure généralisable à d'autres corpus.

Limites : latence d'inférence CPU, sensibilité aux acronymes et erreurs linguistiques, deux échecs PVC du benchmark initial, hallucination d'attribution observée en arabe, stockage local mono-nœud et absence d'audit exhaustif. La réussite des tests fonctionnels ne garantit pas l'absence de vulnérabilités. La protection des historiques après révocation doit être documentée selon les tests effectivement réalisés.

## Documentation complémentaire

- [Application & Cloud](docs/application-cloud.md), [sécurité documentaire](docs/document-security.md).
- [Contrat API RAG](docs/rag-api-contract.md), [pipeline RAG](docs/rag-pipeline.md), [embeddings](docs/embeddings.md).
- [Validation ingestion](docs/ingestion-integration-validation.md), [déploiement Docker RAG](docs/rag-docker-deployment.md), [benchmark JSON](docs/rag-docker-benchmark.json).

## Maintenance et retour arrière

Conserver les images stables par digest, les tags locaux stables et les six volumes. Un retour aux images stables ne restaure pas automatiquement SQLite : réaliser une sauvegarde cohérente avant toute évolution du schéma. Ne pas employer `docker compose down -v`, `docker volume prune`, `kubectl delete pvc` ou un force-push pour mettre à jour cette livraison. Les commandes documentaires ne nécessitent aucun redéploiement.

Le rapport PDF est remis une seule fois au nom du groupe. Le dépôt privé doit être accessible à l'enseignant.

## Validation finale V4/V5

- Version applicative : e8da6e61d7acc06cb2e64b11542bc488d039f31f
- Version stable de secours : 49ef962caadfbb1b0d01fd365b7bd46da21b4c32
- Déploiement mixte : M1/M2 stables et M3 V4/V5.

### Traçabilité des images déployées

| Composant | Digest SHA256 |
|---|---|
| Ingestion M1 | 227474fe7ee6c0296bcbe41c657df32367907589ce5ac2fb5e138699ff26d843 |
| RAG Engine M2 | 9edfae84951b1bda710db57d5e65d90e2d2775a5ed8119a9109a127f0e7cc008 |
| Backend M3 V4/V5 | 4b5de691fc5916da1a850891f95c469408ff36435774a2862c1da01f47eda525 |
| Frontend M3 V4/V5 | 0c491081d49d5b3ae98b47b438c2fcd541186ca60ab9ef8f5684054c04f625f1 |

### Résultats finaux Kubernetes

| Indicateur | Résultat |
|---|---|
| Pods opérationnels | 7/7 |
| PVC persistants | 6/6 |
| NetworkPolicies Calico | 4 |
| Documents officiels | 7 |
| Chunks | 74 |
| Vecteurs Qdrant | 74 |
| Vecteurs résiduels du PDF supprimé | 0 |
| Persistance de l historique | Validée |
| Historique individuel V4 | Validé |
| Noms originaux V5 | Validés |
| DOCUMENT_DELETE_ENABLED | true |
| Fichiers de preuves collectés | 15 |
| Empreintes SHA256 vérifiées par M2 | 14 |

La suppression documentaire est activée pour la démonstration.
Elle reste réservée au compte Admin.

Les résultats finaux ont été confirmés par M2 sur la machine
de soutenance.

