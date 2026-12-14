
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid5, NAMESPACE_URL

from minio_client import (
    list_documents,
    download_document,
    upload_document
)


TEST_DOCUMENTS = [
    "S05 Cours Introduction Kubernetes.pdf",
    "test_cloud_automation.txt",
    "test_docker.docx",
    "test_kubernetes.txt"
]

OWNER_ID = "user1"
COLLECTION = "private-user1"


def migrate_documents():

    existing_documents = set(list_documents())

    migrated = 0

    with TemporaryDirectory() as directory:

        for filename in TEST_DOCUMENTS:

            if filename not in existing_documents:

                print(f"[SKIP] Document absent : {filename}")
                continue

            # Identifiant stable pour eviter les doublons
            document_uuid = uuid5(
                NAMESPACE_URL,
                f"rag-test:{OWNER_ID}:{filename}"
            ).hex

            document_id = f"{document_uuid}_{filename}"

            if document_id in existing_documents:

                print(f"[SKIP] Deja migre : {filename}")
                continue

            destination = Path(directory) / filename

            download_document(
                filename,
                str(destination)
            )

            result = upload_document(
                document_id=document_id,
                filename=filename,
                content=destination.read_bytes(),
                owner_id=OWNER_ID,
                collection=COLLECTION
            )

            print(f"[OK] Document migre : {filename}")
            print("Document ID :", result["document_id"])

            migrated += 1

    print("\n===== MIGRATION =====")
    print("Documents migres :", migrated)
    print("Documents originaux conserves.")


if __name__ == "__main__":
    migrate_documents()
