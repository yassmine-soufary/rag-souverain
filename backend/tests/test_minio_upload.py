
from uuid import uuid4

from app.services.minio_client import (
    client,
    BUCKET,
    upload_document,
    get_document_metadata,
    list_user_documents
)


def main():

    filename = "test_integration.txt"
    content = b"Test integration RAG Souverain"
    document_id = f"{uuid4().hex}_{filename}"

    owner_id = "admin"
    collection = "private-admin"

    try:
        result = upload_document(
            document_id=document_id,
            filename=filename,
            content=content,
            owner_id=owner_id,
            collection=collection
        )

        assert result["document_id"] == document_id
        print("OK - Upload MinIO")

        metadata = get_document_metadata(document_id)

        assert metadata["owner_id"] == owner_id
        assert metadata["filename"] == filename
        assert metadata["collection"] == collection
        assert metadata["size"] == len(content)

        print("OK - Metadonnees")

        admin_documents = list_user_documents("admin")

        assert any(
            doc["document_id"] == document_id
            for doc in admin_documents
        )

        print("OK - Documents admin")

        user_documents = list_user_documents("user1")

        assert not any(
            doc["document_id"] == document_id
            for doc in user_documents
        )

        print("OK - Isolation des utilisateurs")

    finally:
        client.remove_object(BUCKET, document_id)

    print("OK - Nettoyage du document de test")
    print("TOUS LES TESTS MINIO SONT REUSSIS")


if __name__ == "__main__":
    main()
