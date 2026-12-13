
import logging

from pathlib import Path
from uuid import uuid4

from fastapi import (
    APIRouter,
    UploadFile,
    File,
    HTTPException,
    Depends
)

from minio.error import MinioException
from urllib3.exceptions import HTTPError
from starlette.concurrency import run_in_threadpool

from app.security import get_current_user

from app.services.minio_client import (
    upload_document as minio_upload,
    list_user_documents
)


router = APIRouter(tags=["Documents"])

logger = logging.getLogger(__name__)

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt"}

MAX_SIZE = 10 * 1024 * 1024


@router.post("/upload", status_code=201)
async def upload_document(
    file: UploadFile = File(...),
    username: str = Depends(get_current_user)
):

    filename = file.filename or ""

    if not filename or any(
        c in filename for c in ("/", "\\", "\x00")
    ):
        raise HTTPException(
            status_code=400,
            detail="Nom de fichier invalide"
        )

    if Path(filename).suffix.lower() not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail="Format non autorise"
        )

    content = await file.read(MAX_SIZE + 1)

    await file.close()

    if not content:
        raise HTTPException(
            status_code=400,
            detail="Fichier vide"
        )

    if len(content) > MAX_SIZE:
        raise HTTPException(
            status_code=413,
            detail="Fichier trop volumineux"
        )

    document_id = f"{uuid4().hex}_{filename}"

    try:

        result = await run_in_threadpool(
            minio_upload,
            document_id=document_id,
            filename=filename,
            content=content,
            owner_id=username,
            collection=f"private-{username}"
        )

        return {
            "message": "Document importe avec succes",
            "document_id": result["document_id"],
            "filename": result["filename"],
            "size": result["size"]
        }

    except ValueError as error:

        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

    except (MinioException, HTTPError):

        logger.exception("Erreur MinIO")

        raise HTTPException(
            status_code=503,
            detail="Service de stockage indisponible"
        )


@router.get("/documents")
def list_documents(
    username: str = Depends(get_current_user)
):

    try:

        documents = list_user_documents(username)

        return {
            "total": len(documents),
            "documents": documents
        }

    except (MinioException, HTTPError):

        logger.exception("Erreur MinIO")

        raise HTTPException(
            status_code=503,
            detail="Service de stockage indisponible"
        )
