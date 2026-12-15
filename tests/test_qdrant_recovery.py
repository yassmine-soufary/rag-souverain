
import os
import sys
from pathlib import Path
from unittest.mock import patch

# Protect the production collection
# Collection isolation is managed by pytest fixtures.

ROOT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT_DIR))

from rag.config import COLLECTION_NAME
from rag.indexer import (
    create_collection,
    index_document,
    delete_document,
    get_existing_points
)

from test_indexer import load_document_chunks


def test_qdrant_failure_and_recovery():

    assert create_collection.__globals__["COLLECTION_NAME"] == "documents_test"

    create_collection()

    document_id, chunks = load_document_chunks()

    # Use only 3 chunks to make the test faster
    chunks = chunks[:3]

    delete_document(document_id)

    try:

        # Simulate Qdrant failure during upsert
        with patch(
            "rag.indexer.client.upsert",
            side_effect=ConnectionError(
                "Simulated Qdrant unavailability"
            )
        ):

            try:
                index_document(chunks)

            except ConnectionError as error:
                print(f"Expected error: {error}")

            else:
                raise AssertionError(
                    "The indexer must propagate errors"
                )

        print("TEST PASSED: Qdrant error propagated")

        # No points should have been inserted
        assert len(
            get_existing_points(document_id)
        ) == 0

        print("TEST PASSED: failed upsert verified")

        # Simulate recovery by restoring normal upsert
        result = index_document(chunks)

        expected_ids = {
            str(chunk["chunk_id"])
            for chunk in chunks
        }

        assert result["indexed"] == len(chunks)

        assert (
            get_existing_points(document_id)
            == expected_ids
        )

        print("TEST PASSED: indexing recovered")

        # Retry the same operation
        index_document(chunks)

        assert (
            get_existing_points(document_id)
            == expected_ids
        )

        print("TEST PASSED: retry without duplicates")

        # Simulate failure during deletion
        with patch(
            "rag.indexer.client.delete",
            side_effect=ConnectionError(
                "Simulated Qdrant deletion failure"
            )
        ):

            try:
                delete_document(document_id)

            except ConnectionError as error:
                print(f"Expected error: {error}")

            else:
                raise AssertionError(
                    "Deletion errors must be propagated"
                )

        assert (
            get_existing_points(document_id)
            == expected_ids
        )

        print("TEST PASSED: deletion error propagated")

        # Retry deletion after recovery
        delete_document(document_id)

        assert len(
            get_existing_points(document_id)
        ) == 0

        print("TEST PASSED: deletion recovered")

    finally:

        # Clean up the test document
        delete_document(document_id)


if __name__ == "__main__":

    test_qdrant_failure_and_recovery()

    print("\nALL QDRANT RECOVERY TESTS PASSED")
