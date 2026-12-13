
import os
import time

from incremental_ingest import sync_documents

from config import (
    RAG_SYNC_ENABLED,
    RAG_RECONCILE_INTERVAL,
    RAG_INTERNAL_TOKEN
)

from rag_client import RagClient
from sync_manager import SyncManager


CHECK_INTERVAL = int(
    os.getenv("INGEST_CHECK_INTERVAL", "30")
)

if CHECK_INTERVAL <= 0:
    raise ValueError("Intervalle invalide")


def watch_documents():

    print(
        "Surveillance incrementale de MinIO demarree..."
    )

    manager = None
    last_reconciliation = None

    # Initialiser la synchronisation uniquement
    # si elle est activee.
    if RAG_SYNC_ENABLED:

        if not RAG_INTERNAL_TOKEN:
            raise ValueError(
                "Token interne RAG manquant"
            )

        from ingest import OUTPUT_DIR

        manager = SyncManager(
            OUTPUT_DIR,
            RagClient()
        )

        print(
            "Synchronisation automatique RAG activee."
        )

    else:

        print(
            "Synchronisation RAG desactivee."
        )

    try:

        while True:

            ingestion_success = False

            # Phase 1 : ingestion documentaire
            try:

                sync_documents()

                ingestion_success = True

            except Exception as exc:

                print(
                    "[INGEST RETRY]",
                    type(exc).__name__,
                    str(exc)
                )

            # Phase 2 : synchronisation RAG
            # Seulement apres un cycle MinIO reussi.
            if manager is not None and ingestion_success:

                now = time.monotonic()

                reconcile = (
                    last_reconciliation is None
                    or now - last_reconciliation
                    >= RAG_RECONCILE_INTERVAL
                )

                try:

                    stats = manager.synchronize(
                        reconcile=reconcile
                    )

                    if (
                        reconcile
                        and stats["pending"] == 0
                        and stats["failed"] == 0
                    ):

                        last_reconciliation = (
                            time.monotonic()
                        )

                except Exception as exc:

                    print(
                        "[RAG RETRY]",
                        type(exc).__name__,
                        str(exc)
                    )

            time.sleep(CHECK_INTERVAL)

    except KeyboardInterrupt:

        print("Surveillance arretee.")


if __name__ == "__main__":

    watch_documents()
