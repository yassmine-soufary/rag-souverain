# Déploiement Kubernetes du moteur RAG souverain

**Projet :** RAG Souverain — Cloud Computing et Déploiement des Modèles IA
**Responsabilité :** Membre 2 — AI & RAG Engine
**Validation expérimentale :** 14 décembre 2026
**Branche :** `feature/rag-engine`

## 1. Objectif et périmètre

Cette documentation décrit le déploiement local sur Kubernetes du moteur RAG, de la base vectorielle Qdrant et du serveur d'inférence Ollama. Le déploiement vise une exécution CPU, une génération locale sans API d'inférence externe, la persistance des données et la séparation des accès internes. Il constitue la contribution M2 à l'architecture globale comprenant également MinIO, l'ingestion M1, le backend et le frontend M3.

## 2. Architecture

```mermaid
flowchart TD
    B[Backend M3] -->|HTTP 8001 - token backend| R[RAG Engine]
    I[Ingestion M1] -->|HTTP 8001 - token ingestion| R
    R -->|HTTP 6333 / gRPC 6334| Q[Qdrant]
    R -->|HTTP 11434| O[Ollama]
    R --> S[(SQLite - PVC 1 Gio)]
    Q --> V[(Vecteurs - PVC 5 Gio)]
    O --> M[(Modèle - PVC 10 Gio)]
```

Les trois composants M2 utilisent le namespace `rag-souverain`, un Deployment à une réplique, une stratégie `Recreate` et un Service `ClusterIP`. Les applications communiquent par DNS Kubernetes, sans dépendre des adresses IP attribuées aux pods. SQLite est intégré au moteur RAG et ne constitue pas un service supplémentaire.

## 3. Fichiers livrés

| Fichier | Rôle |
|---|---|
| `k8s/qdrant.yaml` | PVC, Deployment et Service Qdrant |
| `k8s/ollama.yaml` | PVC, Deployment et Service Ollama |
| `k8s/rag-engine.yaml` | PVC, Deployment et Service RAG |
| `rag/Dockerfile` | Image CPU avec modèle d'embeddings préchargé |
| `tests/integration_kubernetes_rag.py` | Validation fonctionnelle, persistance et suppression |
| `docs/rag-kubernetes-deployment.md` | Présent guide |

Les Network Policies sont maintenues par M3 dans `k8s/integration/network-policies.yaml` sur la branche d'intégration globale. Aucun doublon n'est créé dans la branche M2.

## 4. Environnement et ressources

Environnement testé : Windows avec Docker Desktop, Minikube 1.39.0, Kubernetes 1.37.0, runtime containerd et CNI Calico. Profil isolé `rag-m2-k8s`, un seul nœud. Le démarrage a demandé 10 CPU et 12 288 Mio de mémoire ; le nœud a annoncé 12 CPU et environ 15,33 Gio. Les paramètres demandés ne constituent donc pas une garantie de capacité effective.

| Composant | Image | CPU demandé / limite | RAM demandée / limite | PVC |
|---|---|---|---|---|
| RAG | `rag-engine:cpu-v1` | 500m / 2 | 1 Gio / 3 Gio | 1 Gio |
| Qdrant | `qdrant/qdrant:v1.15.5` | 250m / 2 | 256 Mio / 2 Gio | 5 Gio |
| Ollama | `ollama/ollama:0.11.10` | 2 / 6 | 4 Gio / 6 Gio | 10 Gio |
| Total M2 | — | 2,75 / 10 | 5,25 Gio / 11 Gio | 16 Gio |

Ces ressources sont des valeurs configurées, non des mesures de consommation maximale. Prévoir une marge pour Kubernetes et les autres composants du projet global. Les PVC utilisent `ReadWriteOnce` et la StorageClass par défaut (`standard`, hostpath Minikube lors du test).

## 5. Procédure de déploiement isolé (PowerShell)

Exécuter depuis la racine du dépôt. Vérifier le code de retour de chaque commande avant de poursuivre. Ne pas utiliser le profil Minikube par défaut ni un cluster partagé pour cette procédure de test.

```powershell
$ctx = 'rag-m2-k8s'
$ns = 'rag-souverain'
minikube start -p $ctx --driver=docker --container-runtime=containerd --cpus=10 --memory=12288 --cni=calico --nodes=1
kubectl --context $ctx get nodes
kubectl --context $ctx -n kube-system rollout status daemonset/calico-node --timeout=300s
kubectl --context $ctx create namespace $ns --dry-run=client -o yaml | kubectl --context $ctx apply -f -
```

### 5.1. Images

```powershell
docker build -f rag/Dockerfile -t rag-engine:cpu-v1 .
docker pull qdrant/qdrant:v1.15.5
docker pull ollama/ollama:0.11.10
foreach ($image in @('rag-engine:cpu-v1','qdrant/qdrant:v1.15.5','ollama/ollama:0.11.10')) {
    minikube image load $image -p $ctx
    if ($LASTEXITCODE -ne 0) { throw "Chargement impossible : $image" }
}
minikube image ls -p $ctx
```

L'image RAG utilise `imagePullPolicy: Never` : elle doit être chargée sur le nœud avant le déploiement. Pour un cluster distant, adapter la référence d'image et la politique de téléchargement avec M3. Le build initial nécessite un accès aux dépendances et au modèle d'embeddings ; l'inférence d'embeddings utilise ensuite les fichiers locaux.

### 5.2. Secrets

Pour un nouveau cluster isolé uniquement, générer deux tokens distincts et conserver leurs valeurs dans un gestionnaire de secrets ou un fichier local ignoré par Git. Ne jamais publier les valeurs ni les afficher dans les journaux. Exemple PowerShell utilisant Python :

```powershell
$backendToken = python -c "import secrets; print(secrets.token_hex(32))"
$ingestionToken = python -c "import secrets; print(secrets.token_hex(32))"
if (-not $backendToken -or -not $ingestionToken -or $backendToken -eq $ingestionToken) { throw 'Tokens invalides' }
$secret = @{
    apiVersion = 'v1'; kind = 'Secret'
    metadata = @{name='rag-secret'; namespace=$ns}
    type = 'Opaque'
    stringData = @{
        RAG_BACKEND_TOKEN = $backendToken
        RAG_INGESTION_TOKEN = $ingestionToken
    }
}
$secret | ConvertTo-Json -Depth 8 | kubectl --context $ctx apply --server-side --field-manager=rag-secrets -f -
```

Ne pas relancer cette génération sur un environnement intégré existant : elle changerait les identifiants partagés. Dans le déploiement global, M3 coordonne la création des secrets et transmet les valeurs correspondantes aux services concernés par un canal sécurisé. Les Secrets Kubernetes ne garantissent pas à eux seuls le chiffrement au repos.

### 5.3. Déploiement des dépendances et du moteur

```powershell
kubectl --context $ctx -n $ns apply --dry-run=server --validate=strict -f k8s/qdrant.yaml -f k8s/ollama.yaml -f k8s/rag-configmap.yaml -f k8s/rag-engine.yaml
kubectl --context $ctx -n $ns apply -f k8s/qdrant.yaml -f k8s/ollama.yaml
kubectl --context $ctx -n $ns rollout status deployment/qdrant --timeout=300s
kubectl --context $ctx -n $ns rollout status deployment/ollama --timeout=300s
kubectl --context $ctx -n $ns exec deployment/ollama -- ollama pull qwen2.5:3b
kubectl --context $ctx -n $ns exec deployment/ollama -- ollama list
kubectl --context $ctx -n $ns apply -f k8s/rag-configmap.yaml -f k8s/rag-engine.yaml
kubectl --context $ctx -n $ns rollout status deployment/rag-engine --timeout=360s
kubectl --context $ctx -n $ns get deployments,pods,svc,pvc
```

Le téléchargement initial du LLM nécessite Internet. Le modèle est stocké dans le PVC Ollama, indépendamment des anciens volumes Docker. Aucun transfert du corpus original n'est effectué. Attendre trois Deployments disponibles et trois PVC `Bound`.

## 6. Configuration applicative

| Variable | Valeur Kubernetes |
|---|---|
| `RAG_HOST` / `RAG_PORT` | `0.0.0.0` / `8001` |
| `QDRANT_URL` | `http://qdrant:6333` |
| `QDRANT_COLLECTION` | `documents` |
| `QDRANT_TIMEOUT` | 30 s |
| `OLLAMA_BASE_URL` | `http://ollama:11434` |
| `OLLAMA_MODEL` | `qwen2.5:3b` |
| `OLLAMA_TIMEOUT` | 180 s |
| `RAG_STATE_DB` | `/app/data/state/revisions.sqlite3` |
| `HF_HUB_OFFLINE`, `TRANSFORMERS_OFFLINE` | `1` |
| `EMBEDDING_LOCAL_ONLY` | `true` |
| `CUDA_VISIBLE_DEVICES` | chaîne vide |

`OLLAMA_MODEL` est prioritaire sur l'ancienne variable `LLM_MODEL`, conservée pour compatibilité. Les embeddings `intfloat/multilingual-e5-small` sont préchargés dans l'image CPU : 384 dimensions, similarité Cosine. Ne pas écraser le chemin local `EMBEDDING_MODEL` de l'image sans fournir les fichiers correspondants.

Ollama utilise `OLLAMA_NUM_PARALLEL=1`, `OLLAMA_MAX_LOADED_MODELS=1` et `OLLAMA_HOST=0.0.0.0:11434`. Le modèle testé possède 3,1 milliards de paramètres, une quantification Q4_K_M et un contexte maximal annoncé de 32 768 tokens ; le pipeline utilise effectivement 4 096 tokens. L'identifiant court observé est `357c53fb659c`.

## 7. Santé et disponibilité

| Composant | Startup / Readiness | Liveness | Périodes startup / ready / live |
|---|---|---|---|
| RAG | `/health/ready` | `/health/live` | 5 / 10 / 20 s |
| Qdrant | `/readyz` | `/livez` | 5 / 10 / 20 s |
| Ollama | `/api/tags` | `/api/tags` | 5 / 10 / 30 s |

Les startup probes tolèrent 60 échecs ; les readiness et liveness probes en tolèrent 3. Les délais unitaires sont de 5 s pour RAG, 3 s pour Qdrant et 5 s pour Ollama (10 s pour sa liveness). La disponibilité HTTP d'Ollama ne prouve pas que le LLM est installé ou chargé en RAM. Le contrôle authentifié `/health/generation` vérifie la disponibilité du modèle configuré ; seule une requête réelle valide la génération.

## 8. Sécurité et intégration réseau

Le moteur RAG s'exécute avec UID/GID 10001, `fsGroup: 10001`, sans élévation de privilèges et sans capabilities Linux. Les trois Deployments désactivent le montage automatique du token de ServiceAccount. Aucun Service M2 n'est exposé par NodePort ou LoadBalancer.

| Consommateur | URL interne | Variable côté consommateur | Secret côté RAG |
|---|---|---|---|
| Backend M3 | `http://rag-engine:8001` | `RAG_API_URL`, `RAG_INTERNAL_TOKEN` | `RAG_BACKEND_TOKEN` |
| Ingestion M1 | `http://rag-engine:8001` | `RAG_ENGINE_URL`, `RAG_INTERNAL_TOKEN` | `RAG_INGESTION_TOKEN` |

Les valeurs globales `BACKEND_RAG_TOKEN` et `INGESTION_RAG_TOKEN` doivent être distinctes et correspondre aux secrets ci-dessus. Délais proposés : backend 210 s, ingestion 180 s ; à confirmer en intégration globale. Activer `RAG_SYNC_ENABLED=true` côté ingestion lorsque les dépendances sont disponibles.

| Policy M3 | Destination | Sources autorisées dans le namespace | Ports TCP |
|---|---|---|---|
| `restrict-minio-access` | MinIO | backend, rag-ingestion | 9000 |
| `restrict-rag-engine-access` | RAG | backend, rag-ingestion | 8001 |
| `restrict-qdrant-access` | Qdrant | rag-engine | 6333, 6334 |
| `restrict-ollama-access` | Ollama | rag-engine | 11434 |

Appliquer le fichier commun après validation fonctionnelle dans le cluster isolé. Version utilisée lors du test : commit `7d1737f` de `feature/global-integration`.

```powershell
git fetch origin
git --no-pager show '7d1737f:k8s/integration/network-policies.yaml' | kubectl --context $ctx -n $ns apply -f -
kubectl --context $ctx -n $ns get networkpolicy
```

Dans la branche globale, appliquer directement le fichier commun après revue. Les policies sont entrantes uniquement et dépendent d'un CNI compatible. Les labels ne remplacent pas l'authentification ; limiter aussi les droits de création et modification des pods. Le trafic interne utilise HTTP, sans TLS configuré dans ces manifests.

## 9. Contrat API interne

| Méthode et endpoint | Autorisation | Fonction |
|---|---|---|
| GET `/health/live`, `/health/ready` | publique dans le réseau autorisé | Probes |
| GET `/health` | token interne | Santé détaillée |
| GET `/health/generation` | backend | Disponibilité du modèle |
| PUT `/internal/documents/{document_id}` | ingestion | Indexation révisionnée |
| GET `/internal/documents` | ingestion | Inventaire |
| DELETE `/internal/documents/{document_id}?revision=N` | ingestion | Suppression révisionnée |
| POST `/rag/query` | backend | Question et périmètre documentaire |

Le backend transmet uniquement les identifiants autorisés par sa logique métier. Le moteur RAG filtre les documents et renvoie les sources. Consulter `docs/rag-api-contract.md` et le schéma OpenAPI pour les payloads complets. Les tests Kubernetes utilisent notamment `document_id`, `fingerprint`, `revision` et `chunks`.

## 10. Validation reproductible

Le script `tests/integration_kubernetes_rag.py` est destiné exclusivement à un cluster de test neuf, avant application des Network Policies. Il utilise des UUID déterministes et un document synthétique. Ne pas l'exécuter sur des données réelles. Après suppression, la révision 2 empêche volontairement le rejeu de l'indexation initiale à la révision 1.

```powershell
$test = 'tests/integration_kubernetes_rag.py'
Get-Content $test -Raw | kubectl --context $ctx -n $ns exec -i deployment/rag-engine -- python - initial
# Relever les UID des pods et des PVC avant et après recréation.
foreach ($app in @('qdrant','ollama','rag-engine')) {
    kubectl --context $ctx -n $ns rollout restart "deployment/$app"
    kubectl --context $ctx -n $ns rollout status "deployment/$app" --timeout=360s
    if ($LASTEXITCODE -ne 0) { throw "Recreation impossible : $app" }
}
Get-Content $test -Raw | kubectl --context $ctx -n $ns exec -i deployment/rag-engine -- python - persistence
Get-Content $test -Raw | kubectl --context $ctx -n $ns exec -i deployment/rag-engine -- python - delete
```

Contrôler les codes de retour avant chaque étape. Après application des policies, les appels au Service RAG depuis son propre pod peuvent être bloqués : utiliser un client autorisé pour les contrôles HTTP, et ne pas affaiblir les policies pour relancer le test.

## 11. Résultats expérimentaux du 14 décembre 2026

### Déploiement et génération

| Indicateur | Résultat observé |
|---|---|
| Deployments disponibles / PVC Bound | 3/3 / 3/3 |
| Démarrage RAG | 15,68 s |
| Téléchargement LLM | 320,97 s |
| Taille du modèle / espace utilisé | 1,9 Go / environ 1,8 Gio |
| Indexation d'un chunk synthétique | 0,098 s |
| Réponse RAG | 15,668 s |
| Réponse attendue et obtenue | `RAG-K8S-6842` |
| Score de similarité | 0,9272846 |
| Sources | Document et chunk exacts |
| Exécution Ollama | 100 % CPU, contexte 4096, taille chargée annoncée 2,4 Go |
| Santé, DNS, intégrité SQLite | OK |
| Scope vide et document inconnu | Aucune source, code absent |
| Sans token / mauvais rôle | HTTP 401 / HTTP 403 |

### Persistance et suppression

| Indicateur | Résultat |
|---|---|
| Recréation Qdrant | 6,86 s |
| Recréation Ollama | 6,94 s |
| Recréation RAG | 17,53 s |
| Durée cumulée des recréations successives | 31,33 s |
| Identités des pods | 3 nouveaux UID |
| Identités des PVC et volumes | Inchangées |
| Modèle, vecteur et révision 1 | Conservés |
| Réponse après recréation | 14,662 s, même code et mêmes sources |
| Suppression | Révision 2, statut deleted |
| Nombre final de vecteurs | 0 |
| Intégrité SQLite | OK |

La révision de suppression est conservée dans SQLite pour empêcher les événements anciens de réintroduire le document. Les anciens volumes Docker sont restés présents. Le test ne démontre pas la survie à une perte complète du nœud ou du disque.

### Isolation réseau

Avant application : 9 connexions TCP autorisées sur 9 testées. Après application : 5 connexions autorisées sur 5 et 10 connexions interdites bloquées sur 10. Les endpoints `/health/live` et `/health/ready` répondent HTTP 200 depuis le backend simulé. Les trois pods de test temporaires ont été supprimés. Les trois pods applicatifs sont restés Running, sans redémarrage inattendu. Les quatre policies sont restées actives.

Les clients M1/M3 étaient simulés par des pods portant les labels attendus. La policy MinIO a été appliquée mais non testée, faute de MinIO dans ce cluster isolé. Les tests réseau ont été effectués après les tests fonctionnels ; aucune génération complète après isolation n'est revendiquée.

## 12. Exploitation et diagnostic

```powershell
kubectl --context $ctx -n $ns get pods -o wide
kubectl --context $ctx -n $ns get pvc
kubectl --context $ctx -n $ns logs deployment/rag-engine --tail=50
kubectl --context $ctx -n $ns describe deployment rag-engine
kubectl --context $ctx -n $ns exec deployment/ollama -- ollama list
kubectl --context $ctx -n $ns exec deployment/ollama -- ollama ps
kubectl --context $ctx -n $ns get events --sort-by=.metadata.creationTimestamp
```

En cas de `ErrImageNeverPull`, vérifier le chargement de l'image RAG dans le bon profil. Si un PVC reste Pending, vérifier la StorageClass et le provisionneur. Si la génération échoue, vérifier le modèle installé, les ressources CPU/RAM, les délais et les policies. Ne jamais afficher les secrets dans les diagnostics partagés.

Pour suspendre le cluster isolé sans supprimer ses ressources : `minikube stop -p rag-m2-k8s`. Ne pas utiliser `minikube delete`, supprimer les PVC ou lancer un nettoyage global Docker si les données doivent être conservées.

## 13. Limites et passage à l'intégration globale

Le déploiement est mononœud et monoréplique, avec stockage local ; il ne fournit ni haute disponibilité ni sauvegarde distante. Les deux latences Kubernetes concernent une seule question synthétique et ne constituent pas un benchmark de charge. La moyenne Docker antérieure de 17,851 s sur six requêtes différentes n'est pas directement comparable. Les limites CPU/RAM et les délais devront être vérifiés avec les sept services actifs. Les tests de sécurité réseau ne couvrent pas les flux sortants ni l'ensemble des scénarios d'attaque.

M3 doit intégrer les trois manifests sans dupliquer les services, harmoniser les secrets, conserver les policies communes, adapter la distribution des images au cluster cible et valider le parcours complet : upload, ingestion, indexation, question authentifiée, sources, révocation et suppression. La validation M2 est terminée sur son périmètre testé ; la validation globale, le commit et la publication de ces nouveaux fichiers restent des opérations distinctes.

## Harmonisation avec le déploiement global

Les paramètres non confidentiels du moteur RAG
sont centralisés dans la ConfigMap rag-config.

Les deux tokens internes restent dans le Secret rag-secret.

### Configuration technique

| Paramètre | Valeur |
|---|---|
| Namespace | rag-souverain |
| Ollama | ollama/ollama:0.11.10 |
| Modèle LLM | qwen2.5:3b |
| Qdrant | qdrant/qdrant:v1.15.5 |
| Service RAG | http://rag-engine:8001 |
| Collection | documents |
| Dimensions | 384 |
| Timeout Ollama | 180 secondes |
| Embeddings | CPU hors ligne |

### Ordre de déploiement

Appliquer la ConfigMap avant le Deployment RAG.

```powershell
kubectl --context rag-m2-k8s -n rag-souverain apply -f k8s/rag-configmap.yaml
kubectl --context rag-m2-k8s -n rag-souverain apply -f k8s/rag-engine.yaml
```

Après modification de la ConfigMap, redémarrer le Deployment.

```powershell
kubectl --context rag-m2-k8s -n rag-souverain rollout restart deployment/rag-engine
kubectl --context rag-m2-k8s -n rag-souverain rollout status deployment/rag-engine --timeout=300s
```

### Préparation du modèle Ollama

```powershell
kubectl --context rag-m2-k8s -n rag-souverain exec deployment/ollama -- ollama pull qwen2.5:3b
kubectl --context rag-m2-k8s -n rag-souverain exec deployment/ollama -- ollama list
```

Les probes Ollama vérifient le serveur, mais pas la
présence du modèle.

Les images locales sont conservées pour Minikube.
Le déploiement GHCR reste à coordonner avec M1 et M3.

La synchronisation ingestion et la cohérence des
secrets globaux restent à valider en intégration.

## Validation multilingue et limites du modele

Le moteur RAG prend en charge les questions en francais,
en anglais et en arabe.

Le modele de generation retenu est Qwen 2.5 3B,
execute localement avec Ollama 0.11.10 sur CPU.
Le modele d'embeddings reste multilingual-e5-small.

### Correction terminologique arabe

Le prompt arabe contient un glossaire technique pour
Container, Containers, Deployment, Scaling, Cluster,
Namespace et Container Image.

Les termes techniques anglais peuvent etre conserves
afin de limiter les traductions ambigues.

Ce glossaire constitue uniquement une aide linguistique.
Il ne doit pas introduire de connaissances absentes
des passages documentaires autorises.

Les instructions francaises et anglaises restent
identiques a leurs versions precedentes.

### Resultats de validation

| Verification | Resultat |
|---|---|
| Non-regression du prompt multilingue | Reussie |
| Preservation des instructions FR et EN | Reussie |
| Preservation des consignes de securite | Reussie |
| Encodage du message arabe | Correct |
| Abstention arabe exacte avec Ollama | Reussie |
| Temps de generation du test d'abstention | 18,362 s |

Le test d'abstention utilise une question sur la capitale
du Japon et un passage documentaire relatif a Kubernetes.
Le modele retourne exactement le message d'insuffisance
des informations documentaires.

### Limites observees

Les premiers essais de generation arabe ont presente
des erreurs de traduction technique et des melanges
de langues, malgre les consignes terminologiques.

Un probleme d'encodage PowerShell a egalement affecte
la transmission du premier diagnostic.

La transmission du code en Base64 a permis de corriger
ce probleme et de valider l'abstention arabe.

La qualite semantique des traductions techniques doit
encore etre reevaluee avec un encodage correct et un
corpus documentaire reel.

La prise en charge multilingue ne constitue donc pas
une garantie de traduction technique parfaite.

Le modele actuel est conserve pour limiter les besoins
en ressources et maintenir la compatibilite du deploiement.

Aucun service externe de traduction ou de generation
n'est ajoute.

### Perimetre de validation

Les tests cibles utilisent des passages synthetiques
et le modele Ollama reel deploye dans Kubernetes.

Ils ne constituent pas une validation complete du
pipeline ingestion, indexation, recherche et generation.

La validation globale E2E reste a effectuer avec
les composants des trois membres du projet.
