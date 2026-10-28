
import time
from minio_client import list_documents
from ingest import ingest_documents

CHECK_INTERVAL = 30  # secondes


def watch_documents():
    print("Surveillance automatique de MinIO démarrée...")
    print("Appuyez sur Ctrl+C pour arrêter.")

    previous_documents = None

    try:
        while True:
            current_documents = set(list_documents())

            if previous_documents is None:
                print("Première ingestion...")
                ingest_documents()

            elif current_documents != previous_documents:
                print("\nChangement détecté dans MinIO !")
                ingest_documents()

            else:
                print("Aucun changement détecté.")

            previous_documents = current_documents

            time.sleep(CHECK_INTERVAL)

    except KeyboardInterrupt:
        print("\nSurveillance arrêtée.")


if __name__ == "__main__":
    watch_documents()
