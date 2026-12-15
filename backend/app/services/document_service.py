from minio.error import S3Error

from app.services.minio_client import (
    client,
    BUCKET,
    get_document_metadata
)

from app.services.permissions import (
    revoke_document,
    get_revocation,
    update_revocation_status
)


def delete_owned_document(document_id, owner_id):

    if not document_id or not owner_id:
        raise ValueError("Identifiant invalide")

    existing = get_revocation(document_id)

    if existing and existing["owner_id"] != owner_id:
        return False

    try:

        metadata = get_document_metadata(document_id)

    except S3Error as error:

        if error.code in (
            "NoSuchKey",
            "NoSuchObject",
            "NotFound"
        ):

            if existing:
                update_revocation_status(
                    document_id,
                    "storage_deleted"
                )
                return True

            return False

        raise

    if not metadata:
        return False

    if metadata.get("owner_id") != owner_id:
        return False

    if metadata.get("document_id") != document_id:
        return False

    # Revoke access before physical deletion.
    revoke_document(document_id, owner_id)

    try:

        client.remove_object(
            BUCKET,
            document_id
        )

    except Exception:

        update_revocation_status(
            document_id,
            "storage_error"
        )

        raise

    update_revocation_status(
        document_id,
        "storage_deleted"
    )

    return True
