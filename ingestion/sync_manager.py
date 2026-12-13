
import hashlib
import json

from pathlib import Path

from incremental_ingest import (
    atomic_json,
    read_manifest
)

from rag_client import RagClientError


SYNC_SCHEMA_VERSION = 1


def load_sync_state(path):

    path = Path(path)

    if not path.exists():

        return {
            "schema_version": SYNC_SCHEMA_VERSION,
            "documents": {}
        }

    with path.open(encoding="utf-8") as file:

        state = json.load(file)

    if state.get("schema_version") != SYNC_SCHEMA_VERSION:

        raise ValueError(
            "Version sync_state non supportee"
        )

    if not isinstance(state.get("documents"), dict):

        raise ValueError(
            "Etat de synchronisation invalide"
        )

    return state


def document_fingerprint(entry, pipeline):

    # Inclure les metadonnees, le pipeline et les chunks
    value = {
        "metadata_fingerprint": entry["fingerprint"],
        "pipeline": pipeline,
        "chunks": entry["chunks"]
    }

    content = json.dumps(
        value,
        sort_keys=True,
        ensure_ascii=False
    ).encode("utf-8")

    return hashlib.sha256(content).hexdigest()


class SyncManager:

    def __init__(self, output_dir, client):

        self.output_dir = Path(output_dir)

        self.manifest_path = (
            self.output_dir / "manifest.json"
        )

        self.state_path = (
            self.output_dir / "sync_state.json"
        )

        self.client = client

    def prepare_operations(self, manifest, state):

        documents = state["documents"]

        active = {}

        # Recuperer les documents indexables
        for entry in manifest["documents"].values():

            document_id = entry["metadata"]["document_id"]

            if not entry["chunks"]:
                continue

            if document_id in active:
                raise ValueError("Document ID duplique")

            active[document_id] = entry

        # Ajouts et modifications
        for document_id, entry in active.items():

            fingerprint = document_fingerprint(
                entry,
                manifest["pipeline"]
            )

            previous = documents.get(document_id)

            if previous is None:

                documents[document_id] = {
                    "revision": 1,
                    "fingerprint": fingerprint,
                    "status": "active",
                    "confirmed_revision": 0
                }

            elif (
                previous["fingerprint"] != fingerprint
                or previous["status"] != "active"
            ):

                previous["revision"] += 1
                previous["fingerprint"] = fingerprint
                previous["status"] = "active"

        # Suppressions et documents non indexables
        for document_id, entry in documents.items():

            if (
                document_id not in active
                and entry["status"] == "active"
            ):

                entry["revision"] += 1
                entry["fingerprint"] = None
                entry["status"] = "deleted"

        return active

    def reconcile_remote(self, state, active):

        remote_documents = self.client.list_documents()

        remote = {}

        # Valider l'inventaire distant avant toute modification.
        for document in remote_documents:

            document_id = document.get("document_id")
            revision = document.get("revision")
            status = document.get("status")

            if (
                not isinstance(document_id, str)
                or not document_id
                or type(revision) is not int
                or revision < 1
                or status not in ("indexed", "deleted", "pending")
                or document_id in remote
            ):
                raise RagClientError(
                    "Inventaire distant invalide"
                )

            remote[document_id] = document

        # Ne pas ecraser silencieusement un etat plus recent.
        for document_id, entry in state["documents"].items():

            distant = remote.get(document_id)

            if (
                distant is not None
                and distant["revision"] > entry["revision"]
            ):
                raise RagClientError(
                    "Conflit de revision : " + document_id
                )

        # Un document inconnu exige une verification manuelle.
        unknown = set(remote) - set(state["documents"])

        if unknown:
            raise RagClientError(
                "Documents distants inconnus"
            )

        repaired = 0

        for document_id, entry in state["documents"].items():

            # Les operations deja en attente seront relancees.
            if entry["confirmed_revision"] != entry["revision"]:
                continue

            distant = remote.get(document_id)

            if entry["status"] == "active":

                expected_ids = {
                    chunk["chunk_id"]
                    for chunk in active[document_id]["chunks"]
                }

                consistent = (
                    distant is not None
                    and distant["status"] == "indexed"
                    and distant["revision"] == entry["revision"]
                    and distant.get("fingerprint")
                        == entry["fingerprint"]
                    and distant.get("chunk_count")
                        == len(expected_ids)
                    and isinstance(
                        distant.get("chunk_ids"), list
                    )
                    and set(distant["chunk_ids"])
                        == expected_ids
                    and len(distant["chunk_ids"])
                        == len(expected_ids)
                )

            else:

                # Verifier la persistance du tombstone distant.
                consistent = (
                    distant is not None
                    and distant["status"] == "deleted"
                    and distant["revision"] == entry["revision"]
                    and distant.get("chunk_count") == 0
                    and distant.get("chunk_ids") == []
                )

            if not consistent:

                entry["revision"] += 1
                repaired += 1

                print(
                    "[SYNC REPAIR]",
                    document_id,
                    "revision:",
                    entry["revision"]
                )

        return repaired

    def synchronize(self, reconcile=False):

        # Ne jamais interpreter un manifest absent
        # comme un corpus vide.
        if not self.manifest_path.exists():

            raise RuntimeError(
                "Manifest d'ingestion absent"
            )

        manifest = read_manifest(
            self.manifest_path
        )

        state = load_sync_state(
            self.state_path
        )


        active = self.prepare_operations(
            manifest,
            state
        )

        # Persister les operations locales avant
        # toute communication avec le moteur RAG.
        atomic_json(
            self.state_path,
            state
        )

        repaired = 0

        if reconcile:

            repaired = self.reconcile_remote(
                state,
                active
            )

            # Persister les nouvelles revisions
            # generees par la reconciliation.
            atomic_json(
                self.state_path,
                state
            )


        stats = {
            "indexed": 0,
            "deleted": 0,
            "unchanged": 0,
            "pending": 0,
            "failed": 0,
            "repaired": repaired
        }

        # Prioriser les suppressions.
        ordered_documents = sorted(
            state["documents"].items(),
            key=lambda item: (
                item[1]["status"] != "deleted",
                item[0]
            )
        )

        for document_id, entry in ordered_documents:

            revision = entry["revision"]

            if entry["confirmed_revision"] == revision:

                stats["unchanged"] += 1
                continue

            try:

                if entry["status"] == "deleted":

                    self.client.delete_document(
                        document_id,
                        revision
                    )

                    action = "deleted"

                else:

                    self.client.index_document(
                        document_id,
                        revision,
                        entry["fingerprint"],
                        active[document_id]["chunks"]
                    )

                    action = "indexed"

            except RagClientError as exc:

                stats["failed"] += 1

                print(
                    "[SYNC RETRY]",
                    document_id,
                    "revision:",
                    revision,
                    str(exc)
                )

                continue

            # Confirmer uniquement apres succes de l'API.
            entry["confirmed_revision"] = revision

            atomic_json(
                self.state_path,
                state
            )

            stats[action] += 1

            print(
                "[SYNC OK]",
                action,
                document_id,
                "revision:",
                revision
            )

        stats["pending"] = sum(
            entry["confirmed_revision"] != entry["revision"]
            for entry in state["documents"].values()
        )

        print("\n===== SYNCHRONISATION RAG =====")

        for name, count in stats.items():

            print(name, ":", count)

        return stats
