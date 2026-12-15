from fastapi import APIRouter, Depends, HTTPException, Response
from app.security import get_current_user
from app.routers.access import active_document
from app.services.permissions import granted_ids
from app.services.minio_client import client, BUCKET, MAX_SIZE
from minio.error import MinioException
from urllib3.exceptions import HTTPError
from pathlib import Path
from urllib.parse import quote
import sqlite3

router = APIRouter(tags=["Documents"])


def authorized_metadata(document_id, username):
    metadata = active_document(document_id)
    if username != "admin" and metadata["owner_id"] != username and document_id not in granted_ids(username):
        raise HTTPException(404, "Document introuvable")
    return metadata


@router.get("/documents/{document_id}/content")
def document_content(document_id: str, username: str = Depends(get_current_user)):
    try:
        metadata = authorized_metadata(document_id, username)
        filename = metadata.get("filename") or "document"
        extension = Path(filename).suffix.lower()
        types = {".pdf": "application/pdf", ".txt": "text/plain", ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"}
        if extension not in types:
            raise HTTPException(415, "Format non pris en charge")
        if metadata["size"] > MAX_SIZE:
            raise HTTPException(413, "Document trop volumineux")
        stream = client.get_object(BUCKET, document_id)
        try:
            content = stream.read(MAX_SIZE + 1)
        finally:
            stream.close()
            stream.release_conn()
        if len(content) > MAX_SIZE:
            raise HTTPException(413, "Document trop volumineux")
        authorized_metadata(document_id, username)
        disposition = "attachment" if extension == ".docx" else "inline"
        return Response(content, media_type=types[extension], headers={
            "Content-Disposition": f"{disposition}; filename*=UTF-8''{quote(filename, safe='')}",
            "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"
        })
    except (MinioException, HTTPError, sqlite3.Error):
        raise HTTPException(503, "Consultation temporairement indisponible")
