
import os

if os.environ.get("RUN_REAL_QDRANT_RECOVERY") != "1":

    if __name__ == "__main__":
        raise SystemExit(
            "Real Qdrant recovery test disabled by default."
        )

    import pytest

    pytest.skip(
        "Real Qdrant recovery requires explicit opt-in.",
        allow_module_level=True,
    )

import sys
import time
import subprocess
from pathlib import Path

# Protect the main collection
os.environ["QDRANT_COLLECTION"] = "documents_test"

ROOT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT_DIR))

from qdrant_client.http.exceptions import ResponseHandlingException

from rag.config import COLLECTION_NAME
from rag.indexer import (
    client,
    create_collection,
    index_document,
    delete_document,
    get_existing_points
)

from test_indexer import load_document_chunks


CONTAINER_NAME = "rag-qdrant"


def stop_qdrant():

    subprocess.run(
        ["docker", "stop", CONTAINER_NAME],
        check=True
    )


def start_qdrant():

    subprocess.run(
        ["docker", "start", CONTAINER_NAME],
        check=True
    )


def wait_for_qdrant(timeout=60):

    deadline = time.monotonic() + timeout

    while time.monotonic() < deadline:

        try:
            client.get_collections()
            print("Qdrant is available")
            return

        except (ResponseHandlingException, ConnectionError):
            time.sleep(2)

    raise TimeoutError(
        "Qdrant did not become available"
    )


def test_real_qdrant_recovery():

    assert COLLECTION_NAME == "documents_test"

    create_collection()

    document_id, chunks = load_document_chunks()

    chunks = chunks[:3]

    expected_ids = {
        str(chunk["chunk_id"])
        for chunk in chunks
    }

    delete_document(document_id)

    try:

        # Step 1: Initial indexing
        index_document(chunks)

        assert (
            get_existing_points(document_id)
            == expected_ids
        )

        print("TEST PASSED: initial indexing")

        # Step 2: Real Qdrant shutdown
        print("\nStopping Qdrant...")

        stop_qdrant()

        try:

            index_document(chunks)

        except (
            ResponseHandlingException,
            ConnectionError
        ) as error:

            print(
                f"Expected connection error: {error}"
            )

        else:

            raise AssertionError(
                "Indexing should fail while Qdrant is stopped"
            )

        print("TEST PASSED: real Qdrant failure detected")

        # Step 3: Restart Qdrant
        print("\nRestarting Qdrant...")

        start_qdrant()

        wait_for_qdrant()

        # Step 4: Verify persistence
        assert (
            get_existing_points(document_id)
            == expected_ids
        )

        print("TEST PASSED: data persisted after restart")

        # Step 5: Retry indexing
        result = index_document(chunks)

        assert result["indexed"] == len(chunks)
        assert result["deleted"] == 0

        assert (
            get_existing_points(document_id)
            == expected_ids
        )

        print("TEST PASSED: recovery without duplicates")

        # Step 6: Verify deletion after recovery
        delete_document(document_id)

        assert len(
            get_existing_points(document_id)
        ) == 0

        print("TEST PASSED: deletion after recovery")

    finally:

        # Ensure Qdrant remains running
        start_qdrant()

        wait_for_qdrant()

        # Clean up test data
        delete_document(document_id)


if __name__ == "__main__":

    test_real_qdrant_recovery()

    print("\nALL REAL QDRANT RECOVERY TESTS PASSED")
