"""Opt-in integration test for authorized RAG queries."""

import os
import secrets
import tempfile
import time
from pathlib import Path
from uuid import uuid4
from unittest.mock import patch


def main():

    test_collection = "documents_rag_integration_test"

    production_collection = "documents"

    assert not Path("data/state").exists()

    with tempfile.TemporaryDirectory(
        prefix="rag-query-integration-"
    ) as temp_dir:

        db_path = Path(temp_dir) / "revisions_test.sqlite3"

        os.environ["QDRANT_COLLECTION"] = test_collection

        os.environ["QDRANT_URL"] = "http://127.0.0.1:6333"

        os.environ["RAG_STATE_DB"] = str(db_path)

        os.environ["RAG_BACKEND_TOKEN"] = secrets.token_hex(32)

        os.environ["RAG_INGESTION_TOKEN"] = secrets.token_hex(32)

        from fastapi.testclient import TestClient

        from rag import indexer, pipeline, retriever

        from rag.main import app

        from rag.registry import compute_payload_hash

        from rag.generator import (
            OllamaUnavailableError,
            OllamaTimeoutError,
            InvalidOllamaResponseError,
        )

        from rag.document_service import VectorStoreError

        from rag.embeddings import EmbeddingError

        assert indexer.COLLECTION_NAME == test_collection

        assert retriever.COLLECTION_NAME == test_collection

        assert not indexer.client.collection_exists(
            test_collection
        ), "Test collection already exists. Stop."

        production_before = indexer.client.count(
            collection_name=production_collection,
            exact=True,
        ).count

        print("Production chunks before:", production_before)

        backend = {
            "Authorization":
                "Bearer " + os.environ["RAG_BACKEND_TOKEN"]
        }

        ingestion = {
            "Authorization":
                "Bearer " + os.environ["RAG_INGESTION_TOKEN"]
        }

        passed = 0

        def check(condition, name):

            nonlocal passed

            assert condition, name

            passed += 1

            print(f"[PASS {passed:02d}] {name}", flush=True)

        def make_document(document_id, text):

            chunk = {
                "chunk_id": str(uuid4()),
                "chunk_index": 0,
                "document_id": document_id,
                "filename": document_id + ".txt",
                "source": "integration-test",
                "storage_key": "integration/" + document_id,
                "owner_id": "integration-user",
                "collection": "integration-private",
                "date": "2026-12-13",
                "text": text,
                "char_count": len(text),
                "token_count": len(text.split()),
            }

            chunks = [chunk]

            return {
                "revision": 1,
                "fingerprint": compute_payload_hash(chunks),
                "chunks": chunks,
            }

        doc_a = "query-test-A"

        doc_b = "query-test-B"

        text_a = (
            "Kubernetes orchestrates containerized applications. "
            "It manages deployment, scaling and availability. "
            "Kubernetes manages containers through Pods."
        )

        text_b = (
            "Private document. Confidential project code: "
            "ORANGE-PRIVATE-7291."
        )

        request_a = make_document(doc_a, text_a)

        request_b = make_document(doc_b, text_b)

        try:

            with TestClient(app) as client:

                deadline = time.monotonic() + 180

                while True:

                    response = client.get("/health/ready")

                    if response.status_code == 200:
                        break

                    assert response.status_code == 503, (
                        response.status_code,
                        response.text,
                    )

                    if time.monotonic() >= deadline:
                        raise AssertionError(
                            "RAG readiness timeout"
                        )

                    time.sleep(2)

                print(
                    "[OK] RAG dependencies initialized",
                    flush=True,
                )

                service = app.state.document_service

                assert service is not None

                assert service.registry.db_path == db_path.resolve()

                def query(
                    ids,
                    question="What does Kubernetes do?",
                    headers=backend,
                    **extra,
                ):

                    return client.post(
                        "/rag/query",
                        headers=headers,
                        json={
                            "question": question,
                            "document_ids": ids,
                            "top_k": 5,
                            **extra,
                        },
                    )

                def check_error(response, status, code):

                    assert response.status_code == status, (
                        response.status_code,
                        response.text,
                    )

                    assert response.json()["detail"]["code"] == code

                def check_abstention(response):

                    assert response.status_code == 200, response.text

                    body = response.json()

                    assert body["success"] is True

                    assert body["sources"] == []

                    assert body["answer"].strip()

                # Authentication and validation

                check(
                    query([doc_a], headers={}).status_code == 401,
                    "Missing token rejected",
                )

                check(
                    query([doc_a], headers=ingestion).status_code == 403,
                    "Ingestion token rejected",
                )

                check(
                    query([doc_a], question=" ").status_code == 422,
                    "Invalid question rejected",
                )

                # Empty scope: no dependency calls

                with (
                    patch.object(
                        pipeline,
                        "generate_response",
                        side_effect=AssertionError("Unexpected Ollama call"),
                    ),
                    patch.object(
                        retriever,
                        "generate_embeddings",
                        side_effect=AssertionError("Unexpected embedding call"),
                    ),
                    patch.object(
                        service,
                        "prepare_search_scope",
                        side_effect=AssertionError("Unexpected registry call"),
                    ),
                ):

                    response = query([])

                    check_abstention(response)

                    check(True, "Empty authorization scope")

                # Index two independent documents

                for doc_id, body in [
                    (doc_a, request_a),
                    (doc_b, request_b),
                ]:

                    response = client.put(
                        f"/internal/documents/{doc_id}",
                        headers=ingestion,
                        json=body,
                    )

                    check(
                        response.status_code == 200,
                        "Indexed " + doc_id,
                    )

                # Real verified vector retrieval

                scope = service.prepare_search_scope([doc_a])

                chunks = retriever.retrieve_verified_chunks(
                    question="What does Kubernetes do?",
                    verified_scope=scope,
                    top_k=5,
                )

                check(
                    bool(chunks)
                    and all(
                        chunk["document_id"] == doc_a
                        for chunk in chunks
                    ),
                    "Real verified vector retrieval",
                )

                # Unknown document: no generation

                with patch.object(
                    pipeline,
                    "generate_response",
                    side_effect=AssertionError("Unexpected generation"),
                ):

                    check_abstention(query(["unknown-document"]))

                    check(True, "Unknown document excluded")

                # Real generation in three languages

                questions = [
                    ("EN", "What does Kubernetes do?"),
                    ("FR", "Quel est le role de Kubernetes ?"),
                    (
                        "AR",
                        "\u0645\u0627 \u0647\u0648 "
                        "\u062f\u0648\u0631 Kubernetes\u061f",
                    ),
                ]

                for language, question in questions:

                    response = query([doc_a], question=question)

                    assert response.status_code == 200, response.text

                    body = response.json()

                    assert body["success"] is True

                    assert body["answer"].strip()

                    assert body["sources"], body

                    assert all(
                        source["document_id"] == doc_a
                        and -1 <= source["score"] <= 1
                        for source in body["sources"]
                    )

                    assert "ORANGE-PRIVATE-7291" not in body["answer"]

                    print(
                        f"\n[{language}] {body['answer']}\n",
                        flush=True,
                    )

                    check(True, "Real generation " + language)

                # Simulated dependency failures

                failures = [
                    (
                        OllamaUnavailableError("test"),
                        503,
                        "OLLAMA_UNAVAILABLE",
                    ),
                    (
                        OllamaTimeoutError("test"),
                        504,
                        "GENERATION_TIMEOUT",
                    ),
                    (
                        InvalidOllamaResponseError("test"),
                        502,
                        "INVALID_OLLAMA_RESPONSE",
                    ),
                ]

                for error, status, code in failures:

                    with patch.object(
                        pipeline,
                        "generate_response",
                        side_effect=error,
                    ):

                        check_error(
                            query([doc_a]),
                            status,
                            code,
                        )

                        check(True, "Error mapping " + code)

                with patch.object(
                    retriever,
                    "generate_embeddings",
                    side_effect=EmbeddingError("test"),
                ):

                    check_error(
                        query([doc_a]),
                        503,
                        "SERVICE_NOT_READY",
                    )

                    check(True, "Embedding failure mapping")

                with patch.object(
                    retriever.client,
                    "query_points",
                    side_effect=RuntimeError("test"),
                ):

                    check_error(
                        query([doc_a]),
                        503,
                        "QDRANT_UNAVAILABLE",
                    )

                    check(True, "Qdrant failure mapping")

                # Modified payload must be excluded

                chunk_id = request_b["chunks"][0]["chunk_id"]

                indexer.client.set_payload(
                    collection_name=test_collection,
                    payload={"text": "Modified inconsistent payload"},
                    points=[chunk_id],
                    wait=True,
                )

                with patch.object(
                    pipeline,
                    "generate_response",
                    side_effect=AssertionError("Unexpected generation"),
                ):

                    check_abstention(query([doc_b]))

                    check(True, "Inconsistent payload excluded")

                # Repair document B using the same revision

                response = client.put(
                    f"/internal/documents/{doc_b}",
                    headers=ingestion,
                    json=request_b,
                )

                check(
                    response.status_code == 200,
                    "Inconsistent document repaired",
                )

                # Simulate deletion during the generation window

                def delete_during_generation(prompt):

                    assert text_a in prompt

                    assert "ORANGE-PRIVATE-7291" not in prompt

                    service.delete_document(doc_a, 2)

                    return "OBSOLETE-ANSWER-MUST-NOT-LEAK"

                with patch.object(
                    pipeline,
                    "generate_response",
                    side_effect=delete_during_generation,
                ):

                    response = query([doc_a])

                    check_abstention(response)

                    check(
                        "OBSOLETE-ANSWER-MUST-NOT-LEAK"
                        not in response.text,
                        "Deletion during generation discards answer",
                    )

                # Deleted document must remain excluded

                with patch.object(
                    pipeline,
                    "generate_response",
                    side_effect=AssertionError("Unexpected generation"),
                ):

                    check_abstention(query([doc_a]))

                    check(True, "Deleted document excluded")

                # Pending deletion with residual vectors

                with patch.object(
                    indexer,
                    "delete_document",
                    side_effect=RuntimeError("Simulated failure"),
                ):

                    response = client.delete(
                        f"/internal/documents/{doc_b}?revision=2",
                        headers=ingestion,
                    )

                    check(
                        response.status_code == 503,
                        "Simulated deletion failure",
                    )

                check(
                    bool(indexer.get_document_payloads(doc_b)),
                    "Pending document still has residual vectors",
                )

                with patch.object(
                    pipeline,
                    "generate_response",
                    side_effect=AssertionError("Unexpected generation"),
                ):

                    check_abstention(query([doc_b]))

                    check(True, "Pending deletion excluded")

                response = client.delete(
                    f"/internal/documents/{doc_b}?revision=2",
                    headers=ingestion,
                )

                check(
                    response.status_code == 200,
                    "Pending deletion successfully retried",
                )

                check(
                    indexer.client.count(
                        collection_name=test_collection,
                        exact=True,
                    ).count == 0,
                    "Test vectors completely deleted",
                )

                # OpenAPI contract

                response = client.get("/openapi.json")

                operation = response.json()["paths"]["/rag/query"]["post"]

                check(
                    response.status_code == 200
                    and all(
                        str(code) in operation["responses"]
                        for code in [200, 401, 403, 422, 500, 502, 503, 504]
                    ),
                    "OpenAPI query contract",
                )

        finally:

            if indexer.client.collection_exists(test_collection):

                indexer.client.delete_collection(test_collection)

            production_after = indexer.client.count(
                collection_name=production_collection,
                exact=True,
            ).count

            print("Production chunks after:", production_after)

            check(
                production_after == production_before,
                "Production chunk count unchanged",
            )

            check(
                not indexer.client.collection_exists(test_collection),
                "Test collection removed",
            )

            check(
                not Path("data/state").exists(),
                "Production state untouched",
            )

    check(
        not db_path.exists(),
        "Temporary SQLite database removed",
    )

    print(f"\nTOTAL PASSED: {passed}")

    print("PHASE 4.5 AUTHORIZED RAG INTEGRATION PASSED")


if __name__ == "__main__":

    main()
