import os
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, StrictBool
from minio.error import MinioException, S3Error
from urllib3.exceptions import HTTPError
import sqlite3
from app.security import get_current_user
from app.users import users
from app.services.minio_client import get_document_metadata
from app.services.permissions import document_grants, set_grant, is_revoked

router = APIRouter(tags=["Permissions"])

def require_admin(username: str = Depends(get_current_user)):
    if username != "admin":
        raise HTTPException(status_code=403, detail="Administration requise")
    return username

class GrantRequest(BaseModel):
    username: str
    allowed: StrictBool

@router.get("/capabilities")
def capabilities(username: str = Depends(get_current_user)):
    return {"role": users[username]["role"], "can_upload": True,
            "can_delete": username == "admin" and os.getenv("DOCUMENT_DELETE_ENABLED", "false").lower() == "true"}

@router.get("/admin/users")
def list_users(admin: str = Depends(require_admin)):
    return [{"username": name, "role": user["role"]} for name, user in users.items()]

def active_document(document_id):
    try:
        if is_revoked(document_id):
            raise HTTPException(status_code=404, detail="Document introuvable")
        metadata = get_document_metadata(document_id)
        if not metadata or metadata.get("document_id") != document_id or not metadata.get("owner_id"):
            raise HTTPException(status_code=404, detail="Document introuvable")
        return metadata
    except S3Error as error:
        if error.code in ("NoSuchKey", "NoSuchObject", "NotFound"):
            raise HTTPException(status_code=404, detail="Document introuvable")
        raise HTTPException(status_code=503, detail="Stockage indisponible")
    except (MinioException, HTTPError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Permissions indisponibles")

@router.get("/admin/documents/{document_id}/permissions")
def read_permissions(document_id: str, admin: str = Depends(require_admin)):
    metadata = active_document(document_id)
    try:
        return {"owner_id": metadata["owner_id"], "granted_users": document_grants(document_id)}
    except sqlite3.Error:
        raise HTTPException(status_code=503, detail="Permissions indisponibles")

@router.put("/admin/documents/{document_id}/permissions")
def change_permission(document_id: str, request: GrantRequest, admin: str = Depends(require_admin)):
    metadata = active_document(document_id)
    if request.username not in users or users[request.username]["role"] != "user":
        raise HTTPException(status_code=400, detail="Utilisateur invalide")
    if request.username == metadata["owner_id"]:
        raise HTTPException(status_code=409, detail="Le proprietaire conserve son acces")
    try:
        set_grant(document_id, request.username, request.allowed)
        return {"owner_id": metadata["owner_id"], "granted_users": document_grants(document_id)}
    except sqlite3.Error:
        raise HTTPException(status_code=503, detail="Permissions indisponibles")
