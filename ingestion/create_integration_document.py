
from uuid import uuid4
from minio_client import (
    upload_document,
    get_document_metadata
)


def create_document():

    filename = "integration_advanced_rag.txt"

    document_id = f"{uuid4().hex}_{filename}"

    content = """
# 1. Introduction au RAG

Le RAG combine la recherche documentaire et
la generation de reponses par un modele de langage.

# 2. Architecture du RAG Souverain

Le systeme utilise plusieurs composants :

- MinIO pour le stockage des documents.
- Qdrant pour la recherche vectorielle.
- FastAPI pour les services backend.
- Un LLM local pour la generation des reponses.

# 3. Advanced Chunking

Le moteur conserve les sections, les paragraphes
et les references des documents.

Il utilise le tokenizer multilingual-e5-small
pour mesurer la taille des passages.

# 4. Securite

Chaque document appartient a une collection.
Les utilisateurs accedent uniquement aux
documents pour lesquels ils sont autorises.
"""

    result = upload_document(
        document_id=document_id,
        filename=filename,
        content=content.strip().encode("utf-8"),
        owner_id="user1",
        collection="private-user1"
    )

    print("\n===== DOCUMENT D'INTEGRATION =====")

    for key, value in result.items():
        print(f"{key} : {value}")

    metadata = get_document_metadata(
        document_id
    )

    print("\n===== METADONNEES MINIO =====")

    for key, value in metadata.items():
        print(f"{key} : {value}")


if __name__ == "__main__":
    create_document()
