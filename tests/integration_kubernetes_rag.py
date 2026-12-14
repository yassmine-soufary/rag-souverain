import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.request
import uuid


BASE = "http://rag-engine:8001"

BACKEND = os.environ["RAG_BACKEND_TOKEN"]
INGESTION = os.environ["RAG_INGESTION_TOKEN"]

DOCUMENT_ID = str(uuid.uuid5(
    uuid.NAMESPACE_URL,
    "rag-m2-kubernetes-validation-document"
))

CHUNK_ID = str(uuid.uuid5(
    uuid.NAMESPACE_URL,
    "rag-m2-kubernetes-validation-chunk"
))

UNKNOWN_ID = str(uuid.uuid5(
    uuid.NAMESPACE_URL,
    "rag-m2-kubernetes-unknown-document"
))

EXPECTED_CODE = "RAG-K8S-6842"

TEXT = (
    "The Kubernetes validation project uses "
    "the unique verification code RAG-K8S-6842. "
    "This code confirms the successful deployment "
    "of the sovereign RAG engine."
)

QUESTION = (
    "What is the unique verification code "
    "of the Kubernetes validation project?"
)


def request(method, path, token=None, payload=None, expected=200):
    headers = {}

    if token:
        headers["Authorization"] = "Bearer " + token

    body = None

    if payload is not None:
        headers["Content-Type"] = "application/json"
        body = json.dumps(payload).encode("utf-8")

    req = urllib.request.Request(
        BASE + path,
        data=body,
        headers=headers,
        method=method
    )

    try:
        with urllib.request.urlopen(req, timeout=210) as response:
            status = response.status
            raw = response.read()
    except urllib.error.HTTPError as exc:
        status = exc.code
        raw = exc.read()

    assert status == expected, (
        f"{method} {path}: "
        f"expected HTTP {expected}, received {status}"
    )

    return json.loads(raw) if raw else {}


def inventory():
    result = request(
        "GET",
        "/internal/documents",
        INGESTION
    )

    if isinstance(result, list):
        return result

    return result["documents"]


def find_document(document_id):
    for item in inventory():
        current_id = item.get(
            "document_id",
            item.get("doc_id")
        )

        if current_id == document_id:
            return item

    return None


def query(document_ids, token=BACKEND, expected=200):
    return request(
        "POST",
        "/rag/query",
        token,
        {
            "question": QUESTION,
            "document_ids": document_ids,
            "top_k": 5
        },
        expected
    )


def verify_answer():
    started = time.perf_counter()

    result = query([DOCUMENT_ID])

    elapsed = time.perf_counter() - started

    assert EXPECTED_CODE in result["answer"], result
    assert result["sources"], "No sources returned"

    assert all(
        source["document_id"] == DOCUMENT_ID
        for source in result["sources"]
    )

    assert any(
        source["chunk_id"] == CHUNK_ID
        for source in result["sources"]
    )

    print("[OK] Correct answer")
    print("[OK] Correct document and chunk sources")
    print("Answer:", result["answer"])
    print("Sources:", json.dumps(result["sources"]))
    print(f"Query duration: {elapsed:.3f} seconds")


def verify_exclusion():
    for scope in [[], [UNKNOWN_ID]]:
        result = query(scope)

        assert EXPECTED_CODE not in result["answer"]
        assert not result["sources"]

    print("[OK] Empty and unauthorized document scopes")


def initial_test():
    assert BACKEND and INGESTION
    assert BACKEND != INGESTION

    existing = find_document(DOCUMENT_ID)

    if existing is not None:
        assert existing["revision"] == 1, (
            "Existing test document has another revision. "
            "Do not overwrite."
        )

    chunk = {
        "chunk_id": CHUNK_ID,
        "chunk_index": 0,
        "document_id": DOCUMENT_ID,
        "filename": "kubernetes-validation.txt",
        "source": "kubernetes-validation.txt",
        "storage_key": "tests/kubernetes-validation.txt",
        "owner_id": "k8s-test-user",
        "collection": "documents",
        "date": "2026-12-14",
        "text": TEXT,
        "char_count": len(TEXT),
        "token_count": len(TEXT.split()),
        "page": None,
        "pages": [],
        "page_start": None,
        "page_end": None,
        "merged_from": []
    }

    payload = {
        "revision": 1,
        "fingerprint": hashlib.sha256(
            TEXT.encode("utf-8")
        ).hexdigest(),
        "chunks": [chunk]
    }

    started = time.perf_counter()

    result = request(
        "PUT",
        "/internal/documents/" + DOCUMENT_ID,
        INGESTION,
        payload
    )

    assert result["document_id"] == DOCUMENT_ID
    assert result["revision"] == 1
    assert result["chunk_count"] == 1

    print("[OK] Document indexed")
    print("Document ID:", DOCUMENT_ID)
    print("Chunk ID:", CHUNK_ID)
    print("Index response:", json.dumps(result))
    print(
        f"Index duration: "
        f"{time.perf_counter() - started:.3f} seconds"
    )

    assert find_document(DOCUMENT_ID) is not None
    print("[OK] Document inventory")

    verify_answer()
    verify_exclusion()

    query([DOCUMENT_ID], token=None, expected=401)
    print("[OK] Missing token rejected: HTTP 401")

    query(
        [DOCUMENT_ID],
        token=INGESTION,
        expected=403
    )
    print("[OK] Ingestion token rejected for query: HTTP 403")

    request(
        "PUT",
        "/internal/documents/" + DOCUMENT_ID,
        BACKEND,
        payload,
        expected=403
    )
    print("[OK] Backend token rejected for indexing: HTTP 403")

    print("DOCUMENT PRESERVED FOR PERSISTENCE TEST")
    print("6.4.A FUNCTIONAL VALIDATION PASSED")


def persistence_test():
    item = find_document(DOCUMENT_ID)

    assert item is not None
    assert item["revision"] == 1

    print("[OK] Document revision preserved")

    verify_answer()

    print("PERSISTENCE VALIDATION PASSED")


def delete_test():
    result = request(
        "DELETE",
        "/internal/documents/" + DOCUMENT_ID + "?revision=2",
        INGESTION
    )

    assert result["document_id"] == DOCUMENT_ID
    assert result["revision"] == 2

    print("[OK] Document deleted")
    print("Delete response:", json.dumps(result))

    result = query([DOCUMENT_ID])

    assert EXPECTED_CODE not in result["answer"]
    assert not result["sources"]

    print("[OK] Deleted document excluded from generation")
    print("DELETION VALIDATION PASSED")


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "initial"

    if mode == "initial":
        initial_test()
    elif mode == "persistence":
        persistence_test()
    elif mode == "delete":
        delete_test()
    else:
        raise ValueError("Unknown test mode: " + mode)
