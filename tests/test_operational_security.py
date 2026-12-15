"""Operational security tests without production state."""

import asyncio
import json
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from rag import health
from rag import main
from rag import middleware
from rag.config import (
    MAX_QUESTION_LENGTH,
    MAX_QUERY_DOCUMENTS,
)


BACKEND_TOKEN = "operational-test-backend-token"
INGESTION_TOKEN = "operational-test-ingestion-token"

BACKEND_HEADERS = {
    "Authorization": f"Bearer {BACKEND_TOKEN}"
}

INGESTION_HEADERS = {
    "Authorization": f"Bearer {INGESTION_TOKEN}"
}


@pytest.fixture
def client(monkeypatch):

    monkeypatch.setattr(
        main, "RAG_BACKEND_TOKEN", BACKEND_TOKEN
    )

    monkeypatch.setattr(
        main, "RAG_INGESTION_TOKEN", INGESTION_TOKEN
    )

    monkeypatch.setattr(
        main.app.state,
        "document_service",
        None,
        raising=False,
    )

    return TestClient(main.app)


def test_liveness_without_dependencies(client):

    response = client.get("/health/live")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_readiness_without_document_service(client):

    response = client.get("/health/ready")

    assert response.status_code == 503

    assert response.json()["detail"]["code"] == (
        "SERVICE_NOT_READY"
    )


def test_internal_health_requires_token(client):

    response = client.get("/health")

    assert response.status_code == 401


def test_generation_requires_backend_role(client):

    response = client.get(
        "/health/generation",
        headers=INGESTION_HEADERS,
    )

    assert response.status_code == 403


def test_generation_ready(client):

    with patch.object(
        health, "check_generation_readiness"
    ):

        response = client.get(
            "/health/generation",
            headers=BACKEND_HEADERS,
        )

    assert response.status_code == 200


def test_generation_unavailable(client):

    with patch.object(
        health,
        "check_generation_readiness",
        side_effect=health.GenerationReadinessError(
            "PRIVATE-ERROR-MARKER"
        ),
    ):

        response = client.get(
            "/health/generation",
            headers=BACKEND_HEADERS,
        )

    assert response.status_code == 503

    assert response.json()["detail"]["code"] == (
        "OLLAMA_UNAVAILABLE"
    )

    assert "PRIVATE-ERROR-MARKER" not in response.text


@pytest.mark.parametrize(
    "method,path,limit_name",
    [
        (
            "POST",
            "/rag/query",
            "MAX_QUERY_BODY_BYTES",
        ),
        (
            "PUT",
            "/internal/documents/test-document",
            "MAX_INDEX_BODY_BYTES",
        ),
    ],
)
def test_oversized_http_body(
    client, monkeypatch, method, path, limit_name
):

    monkeypatch.setattr(
        middleware, limit_name, 128
    )

    response = client.request(
        method,
        path,
        content=b"x" * 129,
        headers=BACKEND_HEADERS,
    )

    assert response.status_code == 413

    assert response.json()["detail"]["code"] == (
        "REQUEST_TOO_LARGE"
    )


def test_invalid_content_length(client):

    response = client.post(
        "/rag/query",
        content=b"{}",
        headers={
            **BACKEND_HEADERS,
            "Content-Length": "invalid",
        },
    )

    assert response.status_code == 400

    assert response.json()["detail"]["code"] == (
        "INVALID_CONTENT_LENGTH"
    )


def test_streamed_body_limit(monkeypatch):

    monkeypatch.setattr(
        middleware, "MAX_QUERY_BODY_BYTES", 128
    )

    messages = iter([
        {
            "type": "http.request",
            "body": b"x" * 80,
            "more_body": True,
        },
        {
            "type": "http.request",
            "body": b"x" * 80,
            "more_body": False,
        },
    ])

    sent = []

    async def receive():
        return next(messages)

    async def send(message):
        sent.append(message)

    async def downstream(scope, receive, send):
        raise AssertionError(
            "Oversized request reached application"
        )

    protected = middleware.RequestBodyLimitMiddleware(
        downstream
    )

    scope = {
        "type": "http",
        "method": "POST",
        "path": "/rag/query",
        "headers": [],
    }

    asyncio.run(
        protected(scope, receive, send)
    )

    assert sent[0]["status"] == 413

    body = json.loads(sent[1]["body"])

    assert body["detail"]["code"] == (
        "REQUEST_TOO_LARGE"
    )


def test_question_length_limit(client):

    response = client.post(
        "/rag/query",
        headers=BACKEND_HEADERS,
        json={
            "question": "x" * (
                MAX_QUESTION_LENGTH + 1
            ),
            "document_ids": [],
        },
    )

    assert response.status_code == 422


def test_document_count_limit(client):

    response = client.post(
        "/rag/query",
        headers=BACKEND_HEADERS,
        json={
            "question": "Test question",
            "document_ids": [
                str(i)
                for i in range(
                    MAX_QUERY_DOCUMENTS + 1
                )
            ],
        },
    )

    assert response.status_code == 422


def test_validation_errors_do_not_leak_data(client):

    marker = "PRIVATE-VALIDATION-MARKER"

    response = client.post(
        "/rag/query",
        headers=BACKEND_HEADERS,
        json={
            "question": {
                "private": marker
            },
            "document_ids": [],
            marker: marker,
        },
    )

    assert response.status_code == 422

    assert marker not in response.text

    for error in response.json()["detail"]:

        assert set(error) == {
            "type", "loc", "msg"
        }


def test_unexpected_error_is_sanitized(client):

    with patch.object(
        health,
        "check_liveness",
        side_effect=RuntimeError(
            "PRIVATE-INTERNAL-MARKER"
        ),
    ):

        response = client.get("/health/live")

    assert response.status_code == 500

    assert response.json()["detail"]["code"] == (
        "INTERNAL_ERROR"
    )

    assert "PRIVATE-INTERNAL-MARKER" not in (
        response.text
    )
