
from app.services.minio_client import (
    client,
    BUCKET,
    get_document_metadata
)

from minio.error import S3Error


def delete_owned_document(document_id, owner_id):

    if not document_id or not owner_id:
        raise ValueError("Identifiant invalide")

    try:
        metadata = get_document_metadata(document_id)

    except S3Error as error:
        if error.code in (
            "NoSuchKey",
            "NoSuchObject",
            "NotFound"
        ):
            return False

        raise

    # Verification du proprietaire
    if metadata["owner_id"] != owner_id:
        return False

    if metadata["document_id"] != document_id:
        return False

    # Suppression du document dans MinIO
    client.remove_object(
        BUCKET,
        document_id
    )

    return True
