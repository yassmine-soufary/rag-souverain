from fastapi import APIRouter, UploadFile, File
from fastapi import HTTPException, Depends
from pathlib import Path
from uuid import uuid4

from app.security import get_current_user

router = APIRouter(tags=["Documents"])

UPLOAD_DIR = Path(__file__).resolve().parents[2] / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt"}
MAX_SIZE = 10 * 1024 * 1024


def get_user_directory(username: str):
    if username not in {"admin", "user1"}:
        raise HTTPException(403, "Utilisateur non autorisé")

    directory = UPLOAD_DIR / username
    directory.mkdir(parents=True, exist_ok=True)

    return directory


@router.post("/upload", status_code=201)
async def upload_document(
    file: UploadFile = File(...),
    username: str = Depends(get_current_user)
):
    filename = Path(file.filename or "").name
    extension = Path(filename).suffix.lower()

    if extension not in ALLOWED_EXTENSIONS:
        raise HTTPException(400, "Format non autorisé")

    content = await file.read(MAX_SIZE + 1)

    if len(content) > MAX_SIZE:
        raise HTTPException(413, "Fichier trop volumineux")

    if not content:
        raise HTTPException(400, "Fichier vide")

    user_directory = get_user_directory(username)

    document_id = f"{uuid4().hex}_{filename}"
    file_path = user_directory / document_id

    file_path.write_bytes(content)

    return {
        "message": "Document importé avec succès",
        "document_id": document_id,
        "filename": filename,
        "size": len(content)
    }


@router.get("/documents")
def list_documents(
    username: str = Depends(get_current_user)
):
    user_directory = get_user_directory(username)

    documents = [
        {
            "document_id": file.name,
            "filename": file.name.split("_", 1)[-1],
            "size": file.stat().st_size
        }
        for file in user_directory.iterdir()
        if file.is_file()
    ]

    return {
        "total": len(documents),
        "documents": documents
    }