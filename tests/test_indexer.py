
import os
import sys
import json
from pathlib import Path

# Protect the production collection
# Collection isolation is managed by pytest fixtures.

# Add project root to Python path
ROOT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT_DIR))

from rag.config import COLLECTION_NAME

from rag.indexer import (
    create_collection,
    index_document,
    get_existing_points,
    delete_document
)


def load_document_chunks():

    file_path = ROOT_DIR / "tests/fixtures/rag_chunks.json"

    with file_path.open(
        "r",
        encoding="utf-8"
    ) as file:
        chunks = json.load(file)

    documents = {}

    for chunk in chunks:

        documents.setdefault(
            chunk["document_id"], []
        ).append(chunk)

    # Select the document with the most chunks
    document_id = max(
        documents,
        key=lambda doc_id: len(documents[doc_id])
    )

    document_chunks = documents[document_id]

    assert len(document_chunks) >= 2

    return document_id, document_chunks


def prepare_test():

    assert create_collection.__globals__["COLLECTION_NAME"] == "documents_test"

    create_collection()

    document_id, chunks = load_document_chunks()

    delete_document(document_id)

    return document_id, chunks


def test_index_one_document():

    document_id, chunks = prepare_test()

    result = index_document(chunks)

    assert result["indexed"] == len(chunks)

    actual_ids = get_existing_points(document_id)

    expected_ids = {
        str(chunk["chunk_id"]) for chunk in chunks
    }

    assert actual_ids == expected_ids

    print("TEST PASSED: initial indexing")


def test_idempotent_indexing():

    document_id, chunks = prepare_test()

    index_document(chunks)

    first_ids = get_existing_points(document_id)

    result = index_document(chunks)

    second_ids = get_existing_points(document_id)

    assert first_ids == second_ids
    assert len(second_ids) == len(chunks)
    assert result["deleted"] == 0

    print("TEST PASSED: no duplicate chunks")


def test_reindex_updated_document():

    document_id, chunks = prepare_test()

    index_document(chunks)

    # Simulate a document modification
    modified_chunks = chunks[:-1]

    result = index_document(modified_chunks)

    remaining_ids = get_existing_points(document_id)

    expected_ids = {
        str(chunk["chunk_id"])
        for chunk in modified_chunks
    }

    assert remaining_ids == expected_ids
    assert result["deleted"] == 1

    print("TEST PASSED: obsolete chunks deleted")


def test_delete_document():

    document_id, chunks = prepare_test()

    index_document(chunks)

    delete_document(document_id)

    remaining_ids = get_existing_points(document_id)

    assert len(remaining_ids) == 0

    # Repeated deletion must also succeed
    delete_document(document_id)

    print("TEST PASSED: document deletion")


if __name__ == "__main__":

    test_index_one_document()

    test_idempotent_indexing()

    test_reindex_updated_document()

    test_delete_document()

    print("\nALL INDEXER TESTS PASSED")
