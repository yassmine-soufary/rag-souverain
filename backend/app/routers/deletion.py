
import logging
import os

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

    # Activation apres validation avec le worker ingestion
    if os.getenv(
        "DOCUMENT_DELETE_ENABLED", "false"
    ).lower() != "true":

        raise HTTPException(
            status_code=503,
            detail="Suppression documentaire non activee"
        )

    try:
        deleted = delete_owned_document(
            document_id,
            username
        )

        if not deleted:
            raise HTTPException(
                status_code=404,
                detail="Document introuvable"
            )

        return {
            "success": True,
            "document_id": document_id,
            "message": "Document supprime du stockage"
        }

    except (MinioException, HTTPError):

        logger.exception(
            "Erreur de suppression documentaire"
        )

        raise HTTPException(
            status_code=503,
            detail="Service de stockage indisponible"
        )
