import logging
import sqlite3

from pathlib import Path
from uuid import uuid4

from fastapi import (
    APIRouter,
    Depends,
    File,
    UploadFile,
    HTTPException
)

from starlette.concurrency import run_in_threadpool

from minio.error import MinioException
from urllib3.exceptions import HTTPError

from app.security import get_current_user

from app.services.minio_client import (
    upload_document as minio_upload,
    list_user_documents
)

from app.services.permissions import (
    filter_authorized_documents
)


router = APIRouter(tags=["Documents"])

logger = logging.getLogger(__name__)

MAX_FILE_SIZE = 10 * 1024 * 1024

ALLOWED_EXTENSIONS = {
    ".pdf",
    ".docx",
    ".txt"
}


@router.post("/upload", status_code=201)
async def upload_document(
    file: UploadFile = File(...),
    username: str = Depends(get_current_user)
):

    filename = Path(
        (file.filename or "").replace("\\", "/")
    ).name

    if not filename or Path(filename).suffix.lower() not in ALLOWED_EXTENSIONS:

        raise HTTPException(
            status_code=400,
            detail="Format de fichier non autorise"
        )

    try:

        content = await file.read(MAX_FILE_SIZE + 1)

    finally:

        await file.close()

    if not content:

        raise HTTPException(
            status_code=400,
            detail="Le fichier est vide"
        )

    if len(content) > MAX_FILE_SIZE:

        raise HTTPException(
            status_code=413,
            detail="Le fichier depasse 10 Mo"
        )

    document_id = f"{uuid4().hex}_{filename}"

    try:

        await run_in_threadpool(
            minio_upload,
            document_id=document_id,
            filename=filename,
            content=content,
            owner_id=username,
            collection=f"private-{username}"
        )

    except ValueError:

        raise HTTPException(
            status_code=400,
            detail="Document invalide"
        )

    except (MinioException, HTTPError):

        logger.exception("MinIO upload failed")

        raise HTTPException(
            status_code=503,
            detail="Stockage indisponible"
        )

    return {
        "message": "Document importe avec succes",
        "document_id": document_id,
        "filename": filename,
        "size": len(content)
    }


@router.get("/documents")
async def get_documents(
    username: str = Depends(get_current_user)
):

    try:

        documents = await run_in_threadpool(
            list_user_documents,
            username
        )

        documents = await run_in_threadpool(
            filter_authorized_documents,
            documents
        )

        return {
            "total": len(documents),
            "documents": documents
        }

    except (MinioException, HTTPError, sqlite3.Error):

        logger.exception("Document listing failed")

        raise HTTPException(
            status_code=503,
            detail="Documents temporairement indisponibles"
        )
