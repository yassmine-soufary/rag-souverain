
from uuid import uuid4
from minio_client import upload_document

filename = "test_docker_watcher.txt"

document_id = f"{uuid4().hex}_{filename}"

content = (
    "Docker permet de deployer notre worker "
    "d ingestion RAG dans un conteneur autonome. "
    "Le worker surveille automatiquement MinIO."
).encode("utf-8")

result = upload_document(
    document_id=document_id,
    filename=filename,
    content=content,
    owner_id="user1",
    collection="private-user1"
)

print("\nDocument de test ajoute avec succes")

print("Document ID :", result["document_id"])
print("Collection :", result["collection"])
print("Taille :", result["size"], "octets")
