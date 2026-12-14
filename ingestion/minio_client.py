
import os
from io import BytesIO
from pathlib import Path
from datetime import datetime, timezone
from mimetypes import guess_type
from uuid import UUID

from dotenv import load_dotenv
from minio import Minio


ROOT = Path(__file__).resolve().parents[1]

load_dotenv(
    ROOT / "infrastructure" / "docker" / ".env",
    override=False
)

password = os.environ["MINIO_ROOT_PASSWORD"]

# Compatibilite avec la configuration locale existante
password = password.replace("$$", "$")

client = Minio(
    os.getenv("MINIO_ENDPOINT", "localhost:9000"),
    access_key=os.environ["MINIO_ROOT_USER"],
    secret_key=password,
    secure=False
)

BUCKET = os.getenv("MINIO_BUCKET", "documents")

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt"}
MAX_SIZE = 10 * 1024 * 1024


def list_documents():
    """Listing interne utilise par le worker."""

    return [
        obj.object_name
        for obj in client.list_objects(
            BUCKET,
            recursive=True
        )
    ]


def download_document(filename, destination):
    """Telecharger un document depuis MinIO."""

    client.fget_object(
        BUCKET,
        filename,
        destination
    )

    print(f"Document telecharge : {destination}")


def upload_document(
    document_id,
    filename,
    content,
    owner_id,
    collection=None
):
    """Stocker un document et ses metadonnees."""

    if not filename or any(
        c in filename for c in ("/", "\\", "\x00")
    ):
        raise ValueError("Nom de fichier invalide")

    if Path(filename).suffix.lower() not in ALLOWED_EXTENSIONS:
        raise ValueError("Format non autorise")

    if not content or len(content) > MAX_SIZE:
        raise ValueError("Taille du fichier invalide")

    # Verifier la convention UUID_filename
    uuid_part, separator, original_name = (
        document_id.partition("_")
    )

    if not separator or original_name != filename:
        raise ValueError("Document ID invalide")

    UUID(uuid_part)

    if not owner_id:
        raise ValueError("Proprietaire obligatoire")

    storage_key = document_id

    if collection is None:
        collection = f"private-{owner_id}"

    date = datetime.now(timezone.utc).isoformat()

    # Encoder le nom pour supporter les caracteres Unicode
    from urllib.parse import quote

    metadata = {
        "document-id": quote(document_id, safe=""),
        "filename": quote(filename, safe=""),
        "owner-id": quote(owner_id, safe=""),
        "collection": quote(collection, safe=""),
        "date": date
    }

    content_type = (
        guess_type(filename)[0]
        or "application/octet-stream"
    )

    client.put_object(
        bucket_name=BUCKET,
        object_name=storage_key,
        data=BytesIO(content),
        length=len(content),
        content_type=content_type,
        metadata=metadata
    )

    return {
        "document_id": document_id,
        "filename": filename,
        "storage_key": storage_key,
        "owner_id": owner_id,
        "collection": collection,
        "date": date,
        "size": len(content)
    }


def get_document_metadata(storage_key):
    """Recuperer les metadonnees d'un objet MinIO."""

    from urllib.parse import unquote

    stat = client.stat_object(
        BUCKET,
        storage_key
    )

    metadata = {
        key.lower(): value
        for key, value in (stat.metadata or {}).items()
    }

    def read_metadata(name):

        value = metadata.get(
            f"x-amz-meta-{name}"
        )

        return unquote(value) if value else None

    return {
        "document_id": read_metadata("document-id"),
        "filename": read_metadata("filename"),
        "storage_key": storage_key,
        "owner_id": read_metadata("owner-id"),
        "collection": read_metadata("collection"),
        "date": read_metadata("date"),
        "size": stat.size,
        "etag": stat.etag,
        "last_modified": (
            stat.last_modified.isoformat()
            if stat.last_modified else None
        )
    }


def list_user_documents(owner_id):
    """Lister uniquement les documents du proprietaire."""

    if not owner_id:
        raise ValueError("Proprietaire obligatoire")

    documents = []

    for storage_key in list_documents():

        metadata = get_document_metadata(
            storage_key
        )

        if (
            metadata["owner_id"] == owner_id
            and metadata["document_id"]
            and metadata["filename"]
        ):

            documents.append({
                "document_id": metadata["document_id"],
                "filename": metadata["filename"],
                "size": metadata["size"]
            })

    return documents


if __name__ == "__main__":

    print("Documents dans MinIO :")

    for filename in list_documents():
        print("-", filename)
