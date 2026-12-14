"""Isolated synthetic corpus for legacy RAG tests."""

import json
from pathlib import Path

import pytest


ISOLATED_MODULES = {
    "test_indexer",
    "test_retriever",
    "test_qdrant_recovery",
}


@pytest.fixture(autouse=True)
def isolated_legacy_vector_store(request, monkeypatch):
    module_name = request.module.__name__.split(".")[-1]

    if module_name not in ISOLATED_MODULES:
        yield
        return

    from qdrant_client import QdrantClient
    import rag.indexer as indexer
    import rag.retriever as retriever

    client = QdrantClient(":memory:")

    try:
        monkeypatch.setattr(indexer, "client", client)
        monkeypatch.setattr(retriever, "client", client)

        monkeypatch.setattr(
            indexer, "COLLECTION_NAME", "documents_test"
        )

        monkeypatch.setattr(
            retriever, "COLLECTION_NAME", "documents_test"
        )

        indexer.create_collection()

        if module_name == "test_retriever":
            fixture = (
                Path(__file__).resolve().parent
                / "fixtures"
                / "rag_chunks.json"
            )

            chunks = json.loads(
                fixture.read_text(encoding="utf-8")
            )

            documents = {}

            for chunk in chunks:
                documents.setdefault(
                    chunk["document_id"], []
                ).append(chunk)

            for document_chunks in documents.values():
                indexer.index_document(document_chunks)

        yield

    finally:
        client.close()
