# RAG Souverain - Securite documentaire et infrastructure

## 1. Authentification utilisateur

- Authentification par JWT.
- Hachage des mots de passe avec Argon2.
- Verification du token pour les routes protegees.

## 2. Isolation documentaire

- Identification du proprietaire du document.
- Stockage des metadonnees dans MinIO.
- Calcul des documents autorises cote backend.
- Transmission exclusive des identifiants autorises au RAG.
- Verification des sources retournees.

## 3. Registre des revocations

Le backend conserve les revocations documentaires dans SQLite.

Une revocation est enregistree avant la suppression physique.

En cas d'echec du stockage, la revocation est conservee.

Les autorisations sont controlees avant et apres la generation
de la reponse RAG.

La persistance SQLite apres redemarrage Kubernetes a ete validee.

## 4. Authentification interservices

Deux tokens internes distincts sont prevus :

- Backend vers RAG Engine.
- Ingestion vers RAG Engine.

Les tokens sont transmis par Authorization Bearer.

Les tokens internes ne remplacent pas le JWT utilisateur.

## 5. Gestion des secrets

Les secrets reels ne doivent jamais etre commites dans Git.

Un script permet de preparer les secrets Kubernetes
a partir des variables locales du fichier .env.

Secrets cibles :

- backend-secret
- minio-secret
- ingestion-secret
- rag-secret

La migration complete des references aux secrets
reste a valider pendant l'integration collective.

## 6. Securite reseau

Des NetworkPolicies restrictives sont preparees pour :

- MinIO
- RAG Engine
- Qdrant
- Ollama

Leur application effective depend du plugin reseau Kubernetes.

Les politiques doivent etre validees dans un environnement isole
avant activation dans le cluster principal.

Les politiques preparees controlent les flux entrants.
Elles ne constituent pas encore une isolation reseau complete.

## 7. Persistance

- PVC MinIO pour les documents.
- PVC SQLite pour les revocations.
- Volume persistant ingestion prevu.
- Persistance Qdrant et Ollama a integrer.

## 8. Environnement de tests

Un environnement Docker Compose distinct est prepare.

- Projet : rag-test
- API : port 8100
- MinIO : port 9100
- Console MinIO : port 9101
- Bucket : documents-test
- Base SQLite de test distincte.
- Identifiants et volumes dedies.

## 9. Limites et validations restantes

- Validation reelle du moteur RAG.
- Synchronisation des deux tokens internes.
- Tests de communication interservices.
- Verification effective des NetworkPolicies.
- Validation du cycle complet de suppression.
- Tests end-to-end des trois composants.
- Validation du pipeline Kubernetes automatique.

La suppression reelle demeure desactivee jusqu'a validation
collective de la synchronisation.

Un risque residuel de concurrence subsiste entre le dernier
controle des permissions et l'envoi de la reponse HTTP.
