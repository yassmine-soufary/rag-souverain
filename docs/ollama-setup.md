# Installation et validation d'Ollama

**Projet :** RAG Souverain  
**Responsable :** Membre 2 — AI & RAG Engine

## 1. Objectif

Installer et tester un modèle de langage local pour générer des réponses sans utiliser une API LLM externe.

## 2. Technologies utilisées

- Ollama
- Qwen2.5 1.5B
- NVIDIA GeForce GTX 1650 (4 Go VRAM)
- Windows

## 3. Commandes exécutées

```bash
ollama pull qwen2.5:1.5b
ollama list
ollama run qwen2.5:1.5b
ollama ps
```

## 4. Résultats obtenus

- Téléchargement du modèle : réussi.
- Taille téléchargée : environ 986 Mo.
- Génération de texte en français : réussie.
- Exécution du modèle : 100 % GPU selon `ollama ps`.
- Contexte observé : 4096 tokens.

## 5. Test de validation

**Question :** Explique en français la différence entre Docker et Kubernetes.

**Résultat :** le modèle a généré une réponse en français présentant les rôles de Docker et Kubernetes.

**Observation :** certaines formulations de la réponse étaient imprécises. Une évaluation avec des documents de référence sera nécessaire.

## 6. Prochaines étapes

- Intégration d'Ollama avec Python.
- Création des embeddings.
- Connexion avec Qdrant.
- Construction du moteur RAG avec citations.