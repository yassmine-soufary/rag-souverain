# Membre 3 - Application et Cloud

## Technologies

- FastAPI et Python
- React et Vite
- JWT et Argon2
- MinIO
- SQLite
- Docker et Docker Compose
- Kubernetes et Minikube
- GitHub Actions
- Pytest
- Nginx

## Fonctionnalites

- Authentification securisee.
- Isolation documentaire par utilisateur.
- Importation PDF, DOCX et TXT.
- Stockage des documents dans MinIO.
- Client REST pour le moteur RAG.
- Affichage des reponses et sources.
- Gestion des erreurs HTTP.
- Registre persistant des revocations.
- Double verification des autorisations RAG.
- Revocation avant suppression physique.
- Maintien de la revocation en cas d'echec.

## Docker Compose

docker compose up -d --build

## Kubernetes

Namespace : rag-souverain

- Deployment backend.
- Deployment frontend.
- Deployment MinIO.
- Services ClusterIP.
- Kubernetes Secrets.
- Readiness et liveness probes.
- PVC MinIO.
- PVC SQLite.

## Validations locales

- Connexion SQLite dans Docker.
- Connexion SQLite dans Kubernetes.
- Persistance SQLite apres redemarrage du pod.
- Construction des images Docker.

## CI/CD

La CI automatise les tests backend, la compilation
React et la construction des images Docker.

Le workflow CD prepare un deploiement de validation
sur un cluster Kubernetes temporaire Kind.

## Integration collective restante

- Instance MinIO unique et partagee.
- Integration du worker ingestion.
- Integration du moteur RAG.
- Integration Qdrant et Ollama.
- Validation du cycle de suppression.
- Harmonisation des timeouts et ressources.
- Tests end-to-end dans un environnement isole.

La suppression reelle reste desactivee jusqu'a
validation collective du cycle complet.
