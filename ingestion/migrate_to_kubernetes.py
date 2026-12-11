
import hashlib

from io import BytesIO
from minio import Minio

from minio_client import (
    client as source_client,
    BUCKET,
    get_document_metadata
)

from ingest import validate_metadata


# Connexion au MinIO Kubernetes
destination_client = Minio(
    "localhost:19000",
    access_key=source_client._provider.retrieve().access_key,
    secret_key=source_client._provider.retrieve().secret_key,
    secure=False
)


def read_content(client, object_name):

    response = client.get_object(
        BUCKET,
        object_name
    )

    try:
        return response.read()

    finally:
        response.close()
        response.release_conn()


def migrate_documents():

    print("===== MIGRATION VERS KUBERNETES =====")

    # Creer le bucket si necessaire
    if not destination_client.bucket_exists(BUCKET):

        destination_client.make_bucket(BUCKET)

        print("[OK] Bucket documents cree")

    migrated = 0
    skipped = 0

    objects = list(
        source_client.list_objects(
            BUCKET,
            recursive=True
        )
    )

    for obj in objects:

        storage_key = obj.object_name

        metadata = get_document_metadata(
            storage_key
        )

        # Ignorer les anciens documents invalides
        if not validate_metadata(metadata):

            print("[SKIP]", storage_key)

            skipped += 1
            continue

        source_stat = source_client.stat_object(
            BUCKET,
            storage_key
        )

        content = read_content(
            source_client,
            storage_key
        )

        # Conserver les metadonnees originales
        original_metadata = {
            key: value
            for key, value in source_stat.metadata.items()
            if key.lower().startswith("x-amz-meta-")
        }

        # Copier le document avec son identifiant
        destination_client.put_object(
            bucket_name=BUCKET,
            object_name=storage_key,
            data=BytesIO(content),
            length=len(content),
            content_type=(
                source_stat.content_type
                or "application/octet-stream"
            ),
            metadata=original_metadata
        )

        # Verifier le contenu copie
        copied_content = read_content(
            destination_client,
            storage_key
        )

        assert hashlib.sha256(content).digest() == (
            hashlib.sha256(copied_content).digest()
        )

        # Verifier les metadonnees copiees
        destination_stat = destination_client.stat_object(
            BUCKET,
            storage_key
        )

        copied_metadata = {
            key.lower(): value
            for key, value in destination_stat.metadata.items()
            if key.lower().startswith("x-amz-meta-")
        }

        assert copied_metadata == {
            key.lower(): value
            for key, value in original_metadata.items()
        }

        migrated += 1

        print("[OK]", storage_key)
        print("     Contenu et metadonnees verifies")

    print("\n===== RESUME MIGRATION =====")
    print("Objets source :", len(objects))
    print("Documents migres :", migrated)
    print("Documents ignores :", skipped)

    print("\nMigration terminee.")


if __name__ == "__main__":
    migrate_documents()
