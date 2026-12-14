
from uuid import uuid4

from minio_client import (
    upload_document,
    get_document_metadata,
    client,
    BUCKET
)

from incremental_ingest import sync_documents


def get_document_chunks(chunks, document_id):

    return [
        chunk
        for chunk in chunks
        if chunk["document_id"] == document_id
    ]


def run_tests():

    filename = "test_incremental_temp.txt"

    document_id = (
        f"{uuid4().hex}_{filename}"
    )

    print("\n===== ETAT INITIAL =====")

    initial_chunks = sync_documents()

    initial_count = len(initial_chunks)

    print("Chunks initiaux :", initial_count)

    content_v1 = (
        "Kubernetes permet de gerer "
        "les applications conteneurisees."
    ).encode("utf-8")

    content_v2 = (
        "Qdrant permet de stocker "
        "et rechercher des vecteurs."
    ).encode("utf-8")

    try:

        # TEST 1 : Ajouter un document

        print("\n===== TEST 1 : AJOUT =====")

        upload_document(
            document_id=document_id,
            filename=filename,
            content=content_v1,
            owner_id="user1",
            collection="private-user1"
        )

        chunks = sync_documents()

        new_chunks = get_document_chunks(
            chunks,
            document_id
        )

        assert len(new_chunks) > 0

        assert any(
            "Kubernetes" in c["text"]
            for c in new_chunks
        )

        assert all(
            c["owner_id"] == "user1"
            for c in new_chunks
        )

        assert len(chunks) == (
            initial_count + len(new_chunks)
        )

        print("[OK] Ajout incremental reel")

        # TEST 2 : Document inchange

        print("\n===== TEST 2 : INCHANGE =====")

        unchanged_chunks = sync_documents()

        assert unchanged_chunks == chunks

        print("[OK] Chunks inchanges conserves")

        # TEST 3 : Modifier le document

        print("\n===== TEST 3 : MODIFICATION =====")

        upload_document(
            document_id=document_id,
            filename=filename,
            content=content_v2,
            owner_id="user1",
            collection="private-user1"
        )

        chunks = sync_documents()

        updated_chunks = get_document_chunks(
            chunks,
            document_id
        )

        assert len(updated_chunks) > 0

        assert any(
            "Qdrant" in c["text"]
            for c in updated_chunks
        )

        assert all(
            "Kubernetes" not in c["text"]
            for c in updated_chunks
        )

        print("[OK] Ancien contenu remplace")

        # TEST 4 : Modifier les permissions

        print("\n===== TEST 4 : PERMISSIONS =====")

        metadata_before = get_document_metadata(
            document_id
        )

        upload_document(
            document_id=document_id,
            filename=filename,
            content=content_v2,
            owner_id="admin",
            collection="private-admin"
        )

        metadata_after = get_document_metadata(
            document_id
        )

        assert (
            metadata_before["etag"]
            == metadata_after["etag"]
        )

        chunks = sync_documents()

        permission_chunks = get_document_chunks(
            chunks,
            document_id
        )

        assert len(permission_chunks) > 0

        assert all(
            c["owner_id"] == "admin"
            and c["collection"] == "private-admin"
            for c in permission_chunks
        )

        print("[OK] Changement de permissions detecte")
        print("[OK] ETag identique")

        # TEST 5 : Supprimer le document

        print("\n===== TEST 5 : SUPPRESSION =====")

        client.remove_object(
            BUCKET,
            document_id
        )

        chunks = sync_documents()

        assert not get_document_chunks(
            chunks,
            document_id
        )

        print("[OK] Chunks du document supprimes")

        # TEST 6 : Verifier le corpus initial

        print("\n===== TEST 6 : ETAT FINAL =====")

        assert chunks == initial_chunks

        print("[OK] Corpus initial intact")

        print("\n===== RESULTAT FINAL =====")

        print("Chunks initiaux :", initial_count)
        print("Chunks finaux :", len(chunks))

        print("\nTous les tests reels sont passes.")

    finally:

        # Nettoyage uniquement du document de test

        client.remove_object(
            BUCKET,
            document_id
        )

        sync_documents()

        print("\nDocument temporaire nettoye.")


if __name__ == "__main__":
    run_tests()
