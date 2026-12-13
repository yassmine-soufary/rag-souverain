import logging
import os
import sqlite3

from fastapi import APIRouter, Depends, HTTPException

from minio.error import MinioException
from urllib3.exceptions import HTTPError

from app.security import get_current_user

from app.services.document_service import (
    delete_owned_document
)


router = APIRouter(tags=["Documents"])

logger = logging.getLogger(__name__)


@router.delete("/documents/{document_id}")
def delete_document(
    document_id: str,
    username: str = Depends(get_current_user)
):

    if os.getenv(
        "DOCUMENT_DELETE_ENABLED",
        "false"
    ).lower() != "true":

        raise HTTPException(
            status_code=503,
            detail={
                "code": "DELETE_DISABLED",
                "message": "Suppression non activee"
            }
        )

    try:

        deleted = delete_owned_document(
            document_id,
            username
        )

        if not deleted:

            raise HTTPException(
                status_code=404,
                detail={
                    "code": "DOCUMENT_NOT_FOUND",
                    "message": "Document introuvable"
                }
            )

        return {
            "success": True,
            "document_id": document_id,
            "status": "storage_deleted",
            "message": (
                "Document revoque et supprime du stockage. "
                "Synchronisation RAG a confirmer."
            )
        }

    except (MinioException, HTTPError):

        logger.exception("Document deletion failed")

        raise HTTPException(
            status_code=503,
            detail={
                "code": "STORAGE_DELETE_ERROR",
                "message": (
                    "Suppression du stockage non confirmee."
                )
            }
        )

    except sqlite3.Error:

        logger.exception("Permission registry failure")

        raise HTTPException(
            status_code=503,
            detail={
                "code": "PERMISSIONS_UNAVAILABLE",
                "message": "Registre des permissions indisponible"
            }
        )
