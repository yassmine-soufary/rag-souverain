
from uuid import uuid4
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from minio_client import (
    upload_document,
    get_document_metadata,
    list_user_documents,
    download_document,
    client,
    BUCKET
)


def run_tests():

    filename = "test_intégration.txt"
    document_id = f"{uuid4().hex}_{filename}"

    content = (
        "Document de test pour Advanced RAG Souverain."
    ).encode("utf-8")

    owner_id = "user1"
    collection = "private-user1"

    try:

        result = upload_document(
            document_id=document_id,
            filename=filename,
            content=content,
            owner_id=owner_id,
            collection=collection
        )

        assert result["document_id"] == document_id

        print("[OK] Upload vers MinIO")

        metadata = get_document_metadata(
            document_id
        )

        assert metadata["document_id"] == document_id
        assert metadata["filename"] == filename
        assert metadata["storage_key"] == document_id

        print("[OK] Identifiant et filename conserves")

        assert metadata["owner_id"] == owner_id
        assert metadata["collection"] == collection

        print("[OK] Proprietaire et collection conserves")

        date = datetime.fromisoformat(metadata["date"])

        assert date.utcoffset().total_seconds() == 0

        print("[OK] Date ISO 8601 en UTC")

        assert metadata["size"] == len(content)

        print("[OK] Taille du fichier correcte")

        user_documents = list_user_documents("user1")

        assert any(
            doc["document_id"] == document_id
            for doc in user_documents
        )

        print("[OK] Document visible par son proprietaire")

        other_documents = list_user_documents("admin")

        assert not any(
            doc["document_id"] == document_id
            for doc in other_documents
        )

        print("[OK] Isolation entre utilisateurs")

        with TemporaryDirectory() as directory:

            destination = Path(directory) / filename

            download_document(
                document_id,
                str(destination)
            )

            assert destination.read_bytes() == content

        print("[OK] Contenu original conserve")

        print("\n===== METADONNEES =====")

        for key, value in metadata.items():
            print(f"{key} : {value}")

        print("\nTous les tests sont passes.")

    finally:

        # Supprimer uniquement le document cree par ce test
        client.remove_object(
            BUCKET,
            document_id
        )

        print("Document temporaire supprime.")


if __name__ == "__main__":
    run_tests()
