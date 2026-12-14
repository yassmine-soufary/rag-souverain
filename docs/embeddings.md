# Implémentation des embeddings multilingues

**Projet :** RAG Souverain

## 1. Objectif

Mettre en place un modèle d'embeddings multilingue permettant de transformer les textes en représentations vectorielles, afin de préparer leur indexation dans Qdrant.

## 2. Technologies utilisées

- Python
- Sentence Transformers
- Hugging Face
- Modèle `intfloat/multilingual-e5-small`

## 3. Fonctionnement

Le modèle d'embeddings transforme chaque texte en un vecteur numérique de 384 dimensions.

Le modèle E5 utilise deux préfixes :

- `passage:` pour les documents à indexer.
- `query:` pour les questions des utilisateurs.

Les vecteurs sont normalisés afin de faciliter les comparaisons de similarité.

## 4. Implémentation

Le fichier `ingestion/embeddings.py` contient une fonction `generate_embeddings()` qui :

1. Reçoit une liste de textes.
2. Ajoute le préfixe adapté.
3. Génère les embeddings avec Sentence Transformers.
4. Normalise les vecteurs.
5. Retourne les vecteurs sous forme de listes numériques.

## 5. Test effectué

Commande :

`python ingestion/embeddings.py`

Résultats obtenus :

```text
Nombre de vecteurs : 3
Dimension : 384
```

**Statut : test réussi.**

Le modèle a été téléchargé et chargé correctement. Trois textes ont été transformés en vecteurs de 384 dimensions.

Des avertissements liés à l'authentification Hugging Face et aux liens symboliques Windows ont été affichés, sans empêcher l'exécution.

## 6. Limites actuelles

Ce test confirme le fonctionnement de la génération d'embeddings.

Il ne valide pas encore la pertinence de la recherche sémantique, la qualité multilingue ni l'intégration avec Qdrant.

## 7. Prochaines étapes

- Stocker les vecteurs dans Qdrant.
- Implémenter la recherche sémantique.
- Comparer les résultats avec des questions de test.
- Connecter la recherche au moteur RAG et au LLM local.
