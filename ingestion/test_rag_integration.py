from uuid import uuid5, NAMESPACE_URL
import unittest
import threading

from pathlib import Path
from tempfile import TemporaryDirectory
from http.server import ThreadingHTTPServer

from incremental_ingest import atomic_json, fingerprint
from rag_client import RagClient
from sync_manager import SyncManager, load_sync_state

from test_rag_client import MockRagAPI, TEST_TOKEN


class TestRagIntegration(unittest.TestCase):

    def setUp(self):

        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)

        self.path = Path(self.directory.name)

        self.server = ThreadingHTTPServer(
            ("127.0.0.1", 0),
            MockRagAPI
        )

        self.server.documents = {}
        self.server.unavailable = False
        self.server.invalid_confirmation = False

        self.thread = threading.Thread(
            target=self.server.serve_forever,
            daemon=True
        )

        self.thread.start()

        self.addCleanup(self.stop_server)

        port = self.server.server_address[1]

        self.client = RagClient(
            base_url=f"http://127.0.0.1:{port}",
            token=TEST_TOKEN,
            timeout=5
        )

        self.manager = SyncManager(
            self.path,
            self.client
        )

        self.document_id = "test_integration.txt"

        self.manifest = {
            "schema_version": 1,
            "pipeline": "pipeline-v1",
            "documents": {}
        }

    def stop_server(self):

        self.server.shutdown()
        self.thread.join()
        self.server.server_close()

    def save_document(self, text, etag, owner="user1"):

        metadata = {
            "document_id": self.document_id,
            "storage_key": self.document_id,
            "owner_id": owner,
            "collection": "private-" + owner,
            "etag": etag
        }

        chunks = [{
            "document_id": self.document_id,
            "chunk_id": str(
                uuid5(
                    NAMESPACE_URL,
                    f"{self.document_id}:1:0"
                )
            ),
            "text": text,
            "owner_id": owner,
            "collection": "private-" + owner
        }]

        self.manifest["documents"][self.document_id] = {
            "metadata": metadata,
            "fingerprint": fingerprint(metadata),
            "chunks": chunks
        }

        self.save_manifest()

    def save_manifest(self):

        atomic_json(
            self.path / "manifest.json",
            self.manifest
        )

    def state(self):

        return load_sync_state(
            self.path / "sync_state.json"
        )["documents"][self.document_id]

    def test_complete_document_lifecycle(self):

        # 1. Ajout initial
        self.save_document(
            "Introduction a Kubernetes", "v1"
        )

        stats = self.manager.synchronize(
            reconcile=True
        )

        self.assertEqual(stats["indexed"], 1)
        self.assertEqual(self.state()["revision"], 1)

        # 2. Aucun changement
        stats = self.manager.synchronize(
            reconcile=True
        )

        self.assertEqual(stats["unchanged"], 1)
        self.assertEqual(stats["repaired"], 0)

        # 3. Modification
        self.save_document(
            "Nouvelle version Kubernetes", "v2"
        )

        stats = self.manager.synchronize()

        self.assertEqual(stats["indexed"], 1)
        self.assertEqual(self.state()["revision"], 2)

        # 4. Panne pendant une modification
        self.server.unavailable = True

        self.save_document(
            "Version finale Kubernetes", "v3"
        )

        stats = self.manager.synchronize()

        self.assertEqual(stats["pending"], 1)
        self.assertEqual(self.state()["revision"], 3)
        self.assertEqual(
            self.state()["confirmed_revision"], 2
        )

        # 5. Redemarrage et reprise
        self.manager = SyncManager(
            self.path,
            self.client
        )

        self.server.unavailable = False

        stats = self.manager.synchronize(
            reconcile=True
        )

        self.assertEqual(stats["pending"], 0)
        self.assertEqual(
            self.state()["confirmed_revision"], 3
        )

        # 6. Perte de l'index distant
        self.server.documents.clear()

        stats = self.manager.synchronize(
            reconcile=True
        )

        self.assertEqual(stats["repaired"], 1)
        self.assertEqual(self.state()["revision"], 4)

        self.assertEqual(
            len(self.client.list_documents()), 1
        )

        # 7. Suppression du document
        self.manifest["documents"].clear()
        self.save_manifest()

        stats = self.manager.synchronize()

        self.assertEqual(stats["deleted"], 1)
        self.assertEqual(stats["pending"], 0)
        self.assertEqual(self.state()["revision"], 5)
        self.assertEqual(
            self.state()["confirmed_revision"], 5
        )
        self.assertEqual(
            self.state()["status"], "deleted"
        )

        self.assertEqual(
            self.client.list_documents(),
            [{
                "document_id": self.document_id,
                "revision": 5,
                "fingerprint": None,
                "status": "deleted",
                "chunk_count": 0,
                "chunk_ids": []
            }]
        )

        # Verifier que le tombstone distant est coherent.
        stats = self.manager.synchronize(
            reconcile=True
        )

        self.assertEqual(stats["repaired"], 0)
        self.assertEqual(stats["unchanged"], 1)
        self.assertEqual(stats["pending"], 0)
        self.assertEqual(self.state()["revision"], 5)

        print("\n[OK] Cycle de vie complet valide")


if __name__ == "__main__":

    unittest.main(verbosity=2)
