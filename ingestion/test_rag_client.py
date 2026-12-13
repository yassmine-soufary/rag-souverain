from uuid import uuid5, NAMESPACE_URL
import json
import unittest
import threading

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs, unquote

from rag_client import RagClient, RagClientError


TEST_TOKEN = "token-simulation"

DOCUMENT_ID = "test_document.txt"

CHUNKS = [
    {
        "document_id": DOCUMENT_ID,
        "chunk_id": str(
            uuid5(
                NAMESPACE_URL,
                f"{DOCUMENT_ID}:1:0"
            )
        ),
        "text": "Kubernetes permet de deployer des applications.",
        "owner_id": "user1",
        "collection": "private-user1"
    }
]

FINGERPRINT = "a" * 64


class MockRagAPI(BaseHTTPRequestHandler):

    def log_message(self, format, *args):
        pass

    def send_json(self, status, data):

        content = json.dumps(data).encode("utf-8")

        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()

        self.wfile.write(content)

    def authorized(self):

        if self.headers.get("Authorization") != (
            f"Bearer {TEST_TOKEN}"
        ):

            self.send_json(401, {
                "error": "Unauthorized"
            })

            return False

        return True

    def do_GET(self):

        if not self.authorized():
            return

        if self.path == "/health":

            self.send_json(200, {
                "status": "ok"
            })

        elif self.path == "/internal/documents":

            self.send_json(200, {
                "documents": list(
                    self.server.documents.values()
                )
            })

        else:

            self.send_json(404, {
                "error": "Not found"
            })

    def do_PUT(self):

        if not self.authorized():
            return

        if self.server.unavailable:

            self.send_json(503, {
                "error": "Qdrant unavailable"
            })

            return

        document_id = unquote(
            self.path.rsplit("/", 1)[-1]
        )

        length = int(
            self.headers["Content-Length"]
        )

        payload = json.loads(
            self.rfile.read(length)
        )

        document = {
            "document_id": document_id,
            "revision": payload["revision"],
            "fingerprint": payload["fingerprint"],
            "chunk_count": len(payload["chunks"]),
            "chunk_ids": [
                c["chunk_id"]
                for c in payload["chunks"]
            ],
            "status": "indexed"
        }

        self.server.documents[document_id] = document

        response = document.copy()

        if self.server.invalid_confirmation:

            response["revision"] += 1

        self.send_json(200, response)

    def do_DELETE(self):

        if not self.authorized():
            return

        parsed = urlparse(self.path)

        document_id = unquote(
            parsed.path.rsplit("/", 1)[-1]
        )

        revision = int(
            parse_qs(parsed.query)["revision"][0]
        )

        self.server.documents[document_id] = {
            "document_id": document_id,
            "revision": revision,
            "fingerprint": None,
            "status": "deleted",
            "chunk_count": 0,
            "chunk_ids": []
        }
        self.send_json(200, {
            "document_id": document_id,
            "revision": revision,
            "status": "deleted"
        })


class TestRagClient(unittest.TestCase):

    @classmethod
    def setUpClass(cls):

        cls.server = ThreadingHTTPServer(
            ("127.0.0.1", 0),
            MockRagAPI
        )

        cls.thread = threading.Thread(
            target=cls.server.serve_forever,
            daemon=True
        )

        cls.thread.start()

        port = cls.server.server_address[1]

        cls.url = f"http://127.0.0.1:{port}"

    @classmethod
    def tearDownClass(cls):

        cls.server.shutdown()
        cls.thread.join()
        cls.server.server_close()

    def setUp(self):

        self.server.documents = {}
        self.server.unavailable = False
        self.server.invalid_confirmation = False

        self.client = RagClient(
            base_url=self.url,
            token=TEST_TOKEN,
            timeout=5
        )

    def index(self, revision=1):

        return self.client.index_document(
            DOCUMENT_ID,
            revision,
            FINGERPRINT,
            CHUNKS
        )

    def test_health(self):

        result = self.client.health()

        self.assertEqual(
            result["status"], "ok"
        )

    def test_index_document(self):

        result = self.index()

        self.assertEqual(
            result["status"], "indexed"
        )

        self.assertEqual(
            result["chunk_count"], 1
        )

    def test_update_document(self):

        self.index(1)

        result = self.index(2)

        self.assertEqual(
            result["revision"], 2
        )

        self.assertEqual(
            len(self.client.list_documents()), 1
        )

    def test_delete_document(self):

        self.index()

        result = self.client.delete_document(
            DOCUMENT_ID, 2
        )

        self.assertEqual(
            result["status"], "deleted"
        )

        self.assertEqual(
            self.client.list_documents(),
            [{
                "document_id": DOCUMENT_ID,
                "revision": 2,
                "fingerprint": None,
                "status": "deleted",
                "chunk_count": 0,
                "chunk_ids": []
            }]
        )

    def test_list_documents(self):

        self.index()

        documents = self.client.list_documents()

        self.assertEqual(
            len(documents), 1
        )

        self.assertEqual(
            documents[0]["document_id"],
            DOCUMENT_ID
        )

    def test_invalid_token(self):

        client = RagClient(
            base_url=self.url,
            token="invalid",
            timeout=5
        )

        with self.assertRaises(RagClientError) as error:

            client.health()

        self.assertEqual(
            error.exception.status_code, 401
        )

    def test_missing_token(self):

        client = RagClient(
            base_url=self.url,
            token=""
        )

        with self.assertRaises(RagClientError):

            client.health()

    def test_qdrant_unavailable(self):

        self.server.unavailable = True

        with self.assertRaises(RagClientError) as error:

            self.index()

        self.assertEqual(
            error.exception.status_code, 503
        )

    def test_invalid_confirmation(self):

        self.server.invalid_confirmation = True

        with self.assertRaises(RagClientError):

            self.index()

    def test_empty_chunks(self):

        with self.assertRaises(ValueError):

            self.client.index_document(
                DOCUMENT_ID,
                1,
                FINGERPRINT,
                []
            )

    def test_invalid_document_id(self):

        with self.assertRaises(ValueError):

            self.client.index_document(
                "another_document",
                1,
                FINGERPRINT,
                CHUNKS
            )

    def test_retry_after_failure(self):

        self.server.unavailable = True

        with self.assertRaises(RagClientError):

            self.index()

        self.server.unavailable = False

        result = self.index()

        self.assertEqual(
            result["status"], "indexed"
        )


if __name__ == "__main__":

    unittest.main(verbosity=2)
