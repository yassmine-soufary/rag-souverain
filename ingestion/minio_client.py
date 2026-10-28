import os
from pathlib import Path

from dotenv import load_dotenv
from minio import Minio

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / "infrastructure" / "docker" / ".env")

client = Minio(
    "localhost:9000",
    access_key=os.environ["MINIO_ROOT_USER"],
    secret_key=os.environ["MINIO_ROOT_PASSWORD"],
    secure=False,
)

BUCKET = "documents"


def list_documents():
    return [
        obj.object_name
        for obj in client.list_objects(BUCKET, recursive=True)
    ]


def download_document(filename, destination):
    client.fget_object(BUCKET, filename, destination)
    print(f"Document téléchargé : {destination}")


if __name__ == "__main__":
    print("Documents dans MinIO :")
    for filename in list_documents():
        print("-", filename)
