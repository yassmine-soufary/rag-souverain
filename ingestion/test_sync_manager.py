from uuid import uuid5, NAMESPACE_URL
import unittest

from pathlib import Path
from tempfile import TemporaryDirectory

from incremental_ingest import atomic_json, fingerprint
from sync_manager import SyncManager, load_sync_state
from rag_client import RagClientError


class FakeRagClient:

    def __init__(self):

        self.documents = {}
        self.calls = []
        self.unavailable = False

    def index_document(
        self,
        document_id,
        revision,
        fingerprint,
        chunks
    ):

        self.calls.append(
            ("PUT", document_id, revision)
        )

        if self.unavailable:
            raise RagClientError("Qdrant indisponible", 503)

        self.documents[document_id] = {
            "revision": revision,
            "fingerprint": fingerprint,
            "chunks": chunks
        }

        return {
            "document_id": document_id,
            "revision": revision,
            "status": "indexed",
            "chunk_count": len(chunks)
        }

    def delete_document(self, document_id, revision):

        self.calls.append(
            ("DELETE", document_id, revision)
        )

        if self.unavailable:
            raise RagClientError("Qdrant indisponible", 503)

        self.documents[document_id] = {
            "revision": revision,
            "fingerprint": None,
            "status": "deleted",
            "chunks": []
        }

        return {
            "document_id": document_id,
            "revision": revision,
            "status": "deleted"
        }
    
    def list_documents(self):

        if self.unavailable:
            raise RagClientError(
                "Qdrant indisponible", 503
            )

        documents = []

        for document_id, entry in self.documents.items():

            chunks = entry.get("chunks", [])

            documents.append({
                "document_id": document_id,
                "revision": entry["revision"],
                "fingerprint": entry.get("fingerprint"),
                "status": entry.get("status", "indexed"),
                "chunk_count": len(chunks),
                "chunk_ids": [
                    c["chunk_id"] for c in chunks
                ]
            })

        return documents



class TestSyncManager(unittest.TestCase):

    def setUp(self):

        self.directory = TemporaryDirectory()

        self.addCleanup(self.directory.cleanup)

        self.path = Path(self.directory.name)

        self.client = FakeRagClient()

        self.manager = SyncManager(
            self.path,
            self.client
        )

        self.manifest = {
            "schema_version": 1,
            "pipeline": "pipeline-v1",
            "documents": {}
        }

        self.save_manifest()

    def save_manifest(self):

        atomic_json(
            self.path / "manifest.json",
            self.manifest
        )

    def add_document(
        self,
        document_id="doc-a",
        text="Introduction a Kubernetes",
        owner="user1",
        etag="v1"
    ):

        metadata = {
            "document_id": document_id,
            "storage_key": document_id,
            "owner_id": owner,
            "collection": "private-" + owner,
            "etag": etag
        }

        chunks = [
            {
                "document_id": document_id,
                "chunk_id": str(
                    uuid5(
                        NAMESPACE_URL,
                        f"{document_id}:1:0"
                    )
                ),
                "text": text,
                "owner_id": owner,
                "collection": "private-" + owner
            }
        ]

        self.manifest["documents"][document_id] = {
            "fingerprint": fingerprint(metadata),
            "metadata": metadata,
            "chunks": chunks
        }

        self.save_manifest()

    def remove_document(self, document_id="doc-a"):

        self.manifest["documents"].pop(
            document_id,
            None
        )

        self.save_manifest()

    def state(self, document_id="doc-a"):

        state = load_sync_state(
            self.path / "sync_state.json"
        )

        return state["documents"][document_id]

    def test_initial_indexation(self):

        self.add_document()

        stats = self.manager.synchronize()

        self.assertEqual(stats["indexed"], 1)
        self.assertEqual(stats["pending"], 0)
        self.assertEqual(self.state()["revision"], 1)
        self.assertEqual(
            self.state()["confirmed_revision"], 1
        )

    def test_unchanged_document(self):

        self.add_document()

        self.manager.synchronize()

        self.client.calls.clear()

        stats = self.manager.synchronize()

        self.assertEqual(stats["unchanged"], 1)
        self.assertEqual(self.client.calls, [])

    def test_document_update(self):

        self.add_document()

        self.manager.synchronize()

        self.add_document(
            text="Nouvelle version Kubernetes",
            etag="v2"
        )

        stats = self.manager.synchronize()

        self.assertEqual(stats["indexed"], 1)
        self.assertEqual(self.state()["revision"], 2)
        self.assertEqual(
            self.state()["confirmed_revision"], 2
        )

        self.assertEqual(
            self.client.documents["doc-a"]["chunks"][0]["text"],
            "Nouvelle version Kubernetes"
        )

    def test_permission_change(self):

        self.add_document()

        self.manager.synchronize()

        self.add_document(owner="admin")

        self.manager.synchronize()

        self.assertEqual(self.state()["revision"], 2)

        self.assertEqual(
            self.client.documents["doc-a"]["chunks"][0]["owner_id"],
            "admin"
        )

    def test_document_deletion(self):

        self.add_document()

        self.manager.synchronize()

        self.remove_document()

        stats = self.manager.synchronize()

        self.assertEqual(stats["deleted"], 1)
        self.assertEqual(stats["pending"], 0)
        self.assertEqual(
            self.client.documents["doc-a"]["status"],
            "deleted"
        )

        self.assertEqual(
            self.client.documents["doc-a"]["chunks"],
            []
        )

        self.assertEqual(
            self.state()["status"], "deleted"
        )

        self.assertEqual(self.state()["revision"], 2)

        self.assertEqual(
            self.state()["confirmed_revision"], 2
        )

    def test_tombstone_persistence(self):

        self.add_document()

        self.manager.synchronize()

        self.remove_document()

        self.manager.synchronize()

        self.manager = SyncManager(
            self.path,
            self.client
        )

        self.client.calls.clear()

        self.manager.synchronize()

        self.assertEqual(self.client.calls, [])

        self.assertEqual(
            self.state()["status"], "deleted"
        )

        self.assertEqual(self.state()["revision"], 2)

    def test_recreate_deleted_document(self):

        self.add_document()

        self.manager.synchronize()

        self.remove_document()

        self.manager.synchronize()

        self.add_document()

        self.manager.synchronize()

        self.assertEqual(self.state()["revision"], 3)

        self.assertEqual(
            self.state()["status"], "active"
        )

    def test_qdrant_failure(self):

        self.add_document()

        self.client.unavailable = True

        stats = self.manager.synchronize()

        self.assertEqual(stats["failed"], 1)
        self.assertEqual(stats["pending"], 1)

        self.assertEqual(self.state()["revision"], 1)

        self.assertEqual(
            self.state()["confirmed_revision"], 0
        )

    def test_retry_after_restart(self):

        self.add_document()

        self.client.unavailable = True

        self.manager.synchronize()

        self.manager = SyncManager(
            self.path,
            self.client
        )

        self.client.unavailable = False

        stats = self.manager.synchronize()

        self.assertEqual(stats["indexed"], 1)
        self.assertEqual(stats["pending"], 0)

        self.assertEqual(self.state()["revision"], 1)

        self.assertEqual(
            self.state()["confirmed_revision"], 1
        )

    def test_deletion_failure_and_retry(self):

        self.add_document()

        self.manager.synchronize()

        self.remove_document()

        self.client.unavailable = True

        stats = self.manager.synchronize()

        self.assertEqual(stats["pending"], 1)

        self.assertEqual(self.state()["revision"], 2)

        self.assertEqual(
            self.state()["confirmed_revision"], 1
        )

        self.client.unavailable = False

        stats = self.manager.synchronize()

        self.assertEqual(stats["deleted"], 1)
        self.assertEqual(stats["pending"], 0)

        self.assertEqual(
            self.state()["confirmed_revision"], 2
        )

    def test_pipeline_change(self):

        self.add_document()

        self.manager.synchronize()

        self.manifest["pipeline"] = "pipeline-v2"

        self.save_manifest()

        stats = self.manager.synchronize()

        self.assertEqual(stats["indexed"], 1)
        self.assertEqual(self.state()["revision"], 2)

    def test_empty_chunks(self):

        self.add_document()

        self.manager.synchronize()

        self.manifest["documents"]["doc-a"]["chunks"] = []

        self.save_manifest()

        stats = self.manager.synchronize()

        self.assertEqual(stats["deleted"], 1)

        self.assertEqual(
            self.state()["status"], "deleted"
        )

    def test_missing_manifest(self):

        self.add_document()

        self.manager.synchronize()

        (self.path / "manifest.json").unlink()

        self.client.calls.clear()

        with self.assertRaises(RuntimeError):

            self.manager.synchronize()

        self.assertEqual(self.client.calls, [])

        self.assertIn("doc-a", self.client.documents)

    def test_update_then_delete_during_failure(self):

        self.add_document()

        self.manager.synchronize()

        self.client.unavailable = True

        self.add_document(
            text="Nouvelle version",
            etag="v2"
        )

        self.manager.synchronize()

        self.assertEqual(self.state()["revision"], 2)

        self.remove_document()

        self.manager.synchronize()

        self.assertEqual(self.state()["revision"], 3)

        self.client.unavailable = False

        self.client.calls.clear()

        stats = self.manager.synchronize()

        self.assertEqual(stats["deleted"], 1)

        self.assertEqual(
            self.client.calls,
            [("DELETE", "doc-a", 3)]
        )

        self.assertEqual(stats["pending"], 0)

        self.assertEqual(
            self.state()["confirmed_revision"], 3
        )


    def test_remote_consistent(self):

        self.add_document()
        self.manager.synchronize()

        self.client.calls.clear()

        stats = self.manager.synchronize(
            reconcile=True
        )

        self.assertEqual(stats["repaired"], 0)
        self.assertEqual(self.client.calls, [])


    def test_remote_data_loss(self):

        self.add_document("doc-a")
        self.add_document("doc-b")

        self.manager.synchronize()

        # Simulation de la perte des donnees Qdrant
        self.client.documents.clear()

        stats = self.manager.synchronize(
            reconcile=True
        )

        self.assertEqual(stats["repaired"], 2)
        self.assertEqual(stats["indexed"], 2)
        self.assertEqual(stats["pending"], 0)

        self.assertEqual(
            self.state("doc-a")["revision"], 2
        )

        self.assertEqual(
            len(self.client.documents), 2
        )


    def test_remote_missing_chunks(self):

        self.add_document()
        self.manager.synchronize()

        # Document distant incomplet
        self.client.documents["doc-a"]["chunks"] = []

        stats = self.manager.synchronize(
            reconcile=True
        )

        self.assertEqual(stats["repaired"], 1)
        self.assertEqual(stats["indexed"], 1)

        self.assertEqual(
            len(
                self.client.documents["doc-a"]["chunks"]
            ),
            1
        )


    def test_remote_wrong_fingerprint(self):

        self.add_document()
        self.manager.synchronize()

        self.client.documents["doc-a"][
            "fingerprint"
        ] = "obsolete"

        stats = self.manager.synchronize(
            reconcile=True
        )

        self.assertEqual(stats["repaired"], 1)
        self.assertEqual(stats["indexed"], 1)


    def test_remote_newer_revision(self):

        self.add_document()
        self.manager.synchronize()

        self.client.documents["doc-a"][
            "revision"
        ] = 10

        self.client.calls.clear()

        with self.assertRaises(RagClientError):

            self.manager.synchronize(
                reconcile=True
            )

        self.assertEqual(self.client.calls, [])
        self.assertEqual(self.state()["revision"], 1)


    def test_unknown_remote_document(self):

        self.add_document()
        self.manager.synchronize()

        self.client.documents["unknown-doc"] = {
            "revision": 1,
            "fingerprint": "unknown",
            "chunks": []
        }

        self.client.calls.clear()

        with self.assertRaises(RagClientError):

            self.manager.synchronize(
                reconcile=True
            )

        self.assertEqual(self.client.calls, [])

        self.assertIn(
            "unknown-doc",
            self.client.documents
        )


    def test_remote_unavailable(self):

        self.add_document()
        self.manager.synchronize()

        before = (
            self.path / "sync_state.json"
        ).read_bytes()

        self.client.unavailable = True

        with self.assertRaises(RagClientError):

            self.manager.synchronize(
                reconcile=True
            )

        after = (
            self.path / "sync_state.json"
        ).read_bytes()

        self.assertEqual(before, after)


    def test_remote_tombstone_loss(self):

        self.add_document()
        self.manager.synchronize()

        self.remove_document()
        self.manager.synchronize()

        # Perte de la trace de suppression distante
        self.client.documents.clear()

        stats = self.manager.synchronize(
            reconcile=True
        )

        self.assertEqual(stats["repaired"], 1)
        self.assertEqual(stats["deleted"], 1)

        self.assertEqual(
            self.state()["revision"], 3
        )

        self.assertEqual(
            self.client.documents["doc-a"]["status"],
            "deleted"
        )


    def test_pending_with_reconciliation(self):

        self.add_document()

        self.client.unavailable = True

        self.manager.synchronize()

        self.client.unavailable = False

        stats = self.manager.synchronize(
            reconcile=True
        )

        self.assertEqual(stats["indexed"], 1)
        self.assertEqual(stats["pending"], 0)
        self.assertEqual(stats["repaired"], 0)

        # Un retry ne doit pas augmenter la revision
        self.assertEqual(
            self.state()["revision"], 1
        )

    def test_persist_update_when_inventory_unavailable(self):

        self.add_document()
        self.manager.synchronize()

        self.add_document(
            text="Nouvelle version",
            etag="v2"
        )

        self.client.unavailable = True

        with self.assertRaises(RagClientError):

            self.manager.synchronize(
                reconcile=True
            )

        self.assertEqual(
            self.state()["revision"], 2
        )

        self.assertEqual(
            self.state()["confirmed_revision"], 1
        )

        # Simulation du redemarrage du worker
        self.manager = SyncManager(
            self.path,
            self.client
        )

        self.client.unavailable = False

        stats = self.manager.synchronize(
            reconcile=True
        )

        self.assertEqual(stats["indexed"], 1)
        self.assertEqual(stats["pending"], 0)

        self.assertEqual(
            self.state()["confirmed_revision"], 2
        )

    def test_remote_pending_unconfirmed_revision(self):

        self.add_document()

        self.client.unavailable = True
        self.manager.synchronize()

        # Le serveur a recu la revision sans la confirmer.
        self.client.documents["doc-a"] = {
            "revision": 1,
            "fingerprint": self.state()["fingerprint"],
            "status": "pending",
            "chunks": []
        }

        self.client.unavailable = False
        self.client.calls.clear()

        stats = self.manager.synchronize(
            reconcile=True
        )

        self.assertEqual(stats["indexed"], 1)
        self.assertEqual(stats["pending"], 0)
        self.assertEqual(stats["repaired"], 0)

        self.assertEqual(
            self.client.calls,
            [("PUT", "doc-a", 1)]
        )

        self.assertEqual(
            self.state()["confirmed_revision"], 1
        )


    def test_remote_pending_confirmed_revision(self):

        self.add_document()
        self.manager.synchronize()

        self.client.documents["doc-a"]["status"] = (
            "pending"
        )

        self.client.calls.clear()

        stats = self.manager.synchronize(
            reconcile=True
        )

        self.assertEqual(stats["repaired"], 1)
        self.assertEqual(stats["indexed"], 1)
        self.assertEqual(stats["pending"], 0)

        self.assertEqual(
            self.client.calls,
            [("PUT", "doc-a", 2)]
        )

        self.assertEqual(
            self.state()["confirmed_revision"], 2
        )


    def test_remote_pending_deletion(self):

        self.add_document()
        self.manager.synchronize()

        self.remove_document()

        self.client.unavailable = True
        self.manager.synchronize()

        self.client.documents["doc-a"]["revision"] = 2
        self.client.documents["doc-a"]["status"] = (
            "pending"
        )

        self.client.unavailable = False
        self.client.calls.clear()

        stats = self.manager.synchronize(
            reconcile=True
        )

        self.assertEqual(stats["deleted"], 1)
        self.assertEqual(stats["pending"], 0)

        self.assertEqual(
            self.client.calls,
            [("DELETE", "doc-a", 2)]
        )

        self.assertEqual(
            self.state()["confirmed_revision"], 2
        )

        self.assertEqual(
            self.client.documents["doc-a"]["status"],
            "deleted"
        )


    def test_remote_pending_newer_revision(self):

        self.add_document()
        self.manager.synchronize()

        self.client.documents["doc-a"]["revision"] = 10
        self.client.documents["doc-a"]["status"] = (
            "pending"
        )

        self.client.calls.clear()

        with self.assertRaises(RagClientError):

            self.manager.synchronize(
                reconcile=True
            )

        self.assertEqual(self.client.calls, [])

        self.assertEqual(
            self.state()["revision"], 1
        )

if __name__ == "__main__":

    unittest.main(verbosity=2)
