"""Opt-in integration test for operational health checks."""

import os
import time
import secrets

from pathlib import Path
from threading import Event
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4


def main():

    assert not Path("data/state").exists()

    collection = (
        "documents_health_test_" + uuid4().hex
    )

    backend_token = secrets.token_hex(32)
    ingestion_token = secrets.token_hex(32)

    passed = 0

    def check(condition, name):

        nonlocal passed

        assert condition, name

        passed += 1

        print(f"[PASS] {passed}. {name}")

    with TemporaryDirectory(
        prefix="rag-health-integration-"
    ) as directory:

        db_path = (
            Path(directory) / "revisions_test.sqlite3"
        )

        os.environ["RAG_STATE_DB"] = str(db_path)

        os.environ["QDRANT_COLLECTION"] = collection

        os.environ["QDRANT_URL"] = (
            "http://127.0.0.1:6333"
        )

        os.environ["RAG_BACKEND_TOKEN"] = (
            backend_token
        )

        os.environ["RAG_INGESTION_TOKEN"] = (
            ingestion_token
        )

        from fastapi.testclient import TestClient
        from qdrant_client import QdrantClient

        from rag import config, health
        from rag.main import app
        from rag.registry import DocumentRegistry
        from rag.embeddings import is_model_loaded

        assert config.COLLECTION_NAME == collection

        assert Path(
            config.RAG_STATE_DB
        ).resolve() == db_path.resolve()

        qdrant = QdrantClient(
            url=config.QDRANT_URL,
            timeout=10,
        )

        backend_headers = {
            "Authorization": f"Bearer {backend_token}"
        }

        ingestion_headers = {
            "Authorization": f"Bearer {ingestion_token}"
        }

        assert not qdrant.collection_exists(collection)

        production_before = qdrant.count(
            collection_name="documents",
            exact=True,
        ).count

        print(
            "Production vectors before:",
            production_before,
        )

        startup_failed = Event()
        allow_initialization = Event()
        retry_observed = Event()

        original_initialize = DocumentRegistry.initialize

        def controlled_initialize(registry):

            if not allow_initialization.is_set():

                startup_failed.set()

                raise RuntimeError(
                    "SIMULATED-STARTUP-FAILURE"
                )

            retry_observed.set()

            return original_initialize(registry)

        try:

            with patch.object(
                DocumentRegistry,
                "initialize",
                new=controlled_initialize,
            ), TestClient(app) as client:

                check(
                    startup_failed.wait(timeout=30),
                    "Startup initialization failure observed",
                )

                response = client.get("/health/ready")

                check(
                    response.status_code == 503
                    and response.json()["detail"]["code"]
                    == "SERVICE_NOT_READY"
                    and "SIMULATED-STARTUP-FAILURE"
                    not in response.text,
                    "Readiness rejected during startup failure",
                )

                check(
                    client.get("/health/live").status_code
                    == 200,
                    "Liveness preserved during startup failure",
                )

                check(
                    app.state.document_service is None,
                    "Document service unavailable before recovery",
                )

                allow_initialization.set()

                response = client.get("/health/live")

                check(
                    response.status_code == 200,
                    "Liveness during application lifecycle",
                )

                deadline = time.monotonic() + 180

                while True:

                    response = client.get(
                        "/health/ready"
                    )

                    if response.status_code == 200:

                        break

                    assert response.status_code == 503

                    if time.monotonic() >= deadline:

                        raise AssertionError(
                            "Readiness timeout"
                        )

                    time.sleep(2)

                check(
                    response.status_code == 200,
                    "Real dependencies initialized",
                )

                check(
                    retry_observed.is_set(),
                    "Automatic startup retry succeeded",
                )

                service = app.state.document_service

                check(
                    service is not None
                    and Path(
                        service.registry.db_path
                    ).resolve() == db_path.resolve()
                    and db_path.is_file(),
                    "Isolated SQLite registry initialized",
                )

                check(
                    qdrant.collection_exists(collection),
                    "Isolated Qdrant collection initialized",
                )

                check(
                    is_model_loaded(),
                    "Real embedding model loaded",
                )

                response = client.get(
                    "/health",
                    headers=ingestion_headers,
                )

                check(
                    response.status_code == 200,
                    "Authenticated internal health ready",
                )

                response = client.get(
                    "/health/generation",
                    headers=backend_headers,
                )

                check(
                    response.status_code == 200
                    and response.json()["model"]
                    == config.LLM_MODEL,
                    "Real Ollama configured model available",
                )

                with patch.object(
                    config,
                    "LLM_MODEL",
                    "missing-health-test-model:latest",
                ):

                    response = client.get(
                        "/health/generation",
                        headers=backend_headers,
                    )

                    check(
                        response.status_code == 503
                        and response.json()["detail"]["code"]
                        == "OLLAMA_UNAVAILABLE",
                        "Missing Ollama model rejected",
                    )

                    check(
                        client.get(
                            "/health/ready"
                        ).status_code == 200,
                        "Document readiness independent of LLM",
                    )

                with patch.object(
                    health.requests,
                    "get",
                    side_effect=health.requests.ConnectionError(
                        "SIMULATED-PRIVATE-FAILURE"
                    ),
                ):

                    response = client.get(
                        "/health/ready"
                    )

                    check(
                        response.status_code == 503
                        and response.json()["detail"]["code"]
                        == "SERVICE_NOT_READY"
                        and "SIMULATED-PRIVATE-FAILURE"
                        not in response.text,
                        "Simulated Qdrant outage detected",
                    )

                    check(
                        client.get(
                            "/health/live"
                        ).status_code == 200,
                        "Liveness preserved during outage",
                    )

                check(
                    client.get(
                        "/health/ready"
                    ).status_code == 200,
                    "Readiness restored after simulation",
                )

                response = client.get(
                    "/internal/documents",
                    headers=ingestion_headers,
                )

                check(
                    response.status_code == 200
                    and response.json()["documents"] == [],
                    "Isolated document inventory available",
                )

            check(
                app.state.document_service is None,
                "Application lifecycle shutdown completed",
            )

        finally:

            try:

                if qdrant.collection_exists(collection):

                    qdrant.delete_collection(collection)

                check(
                    not qdrant.collection_exists(collection),
                    "Test collection removed",
                )

                production_after = qdrant.count(
                    collection_name="documents",
                    exact=True,
                ).count

                print(
                    "Production vectors after:",
                    production_after,
                )

                check(
                    production_before == production_after,
                    "Production vector count unchanged",
                )

            finally:

                qdrant.close()

    check(
        not db_path.exists(),
        "Temporary SQLite registry removed",
    )

    check(
        not Path("data/state").exists(),
        "Production SQLite state untouched",
    )

    print(f"TOTAL PASSED: {passed}")

    print("PHASE 4.6 OPERATIONAL HEALTH PASSED")


if __name__ == "__main__":

    main()
