from unittest.mock import AsyncMock, patch

import pytest

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.routers import rag

from app.security import get_current_user

from app.services import permissions

from app.services.document_service import (
    delete_owned_document
)


def test_document_revocation():

    permissions.revoke_document(
        "doc1",
        "admin"
    )

    assert permissions.is_revoked("doc1")
    assert not permissions.is_revoked("doc2")


def test_revoked_documents_are_filtered():

    permissions.revoke_document(
        "doc1",
        "admin"
    )

    documents = [
        {"document_id": "doc1"},
        {"document_id": "doc2"}
    ]

    result = permissions.filter_authorized_documents(
        documents
    )

    assert result == [
        {"document_id": "doc2"}
    ]


def test_revocation_is_persistent():

    permissions.revoke_document(
        "doc1",
        "admin"
    )

    result = permissions.get_revocation("doc1")

    assert result["owner_id"] == "admin"
    assert result["status"] == "pending"


def test_revocation_is_idempotent():

    permissions.revoke_document("doc1", "admin")
    permissions.revoke_document("doc1", "admin")

    assert permissions.get_revoked_ids() == {"doc1"}


def test_revocation_before_physical_deletion():

    def fake_remove(bucket, document_id):

        assert permissions.is_revoked(document_id)

    with patch(
        "app.services.document_service.get_document_metadata",
        return_value={
            "owner_id": "admin",
            "document_id": "doc1"
        }
    ), patch(
        "app.services.document_service.client.remove_object",
        side_effect=fake_remove
    ):

        assert delete_owned_document("doc1", "admin")

    assert permissions.get_revocation(
        "doc1"
    )["status"] == "storage_deleted"


def test_storage_failure_keeps_revocation():

    with patch(
        "app.services.document_service.get_document_metadata",
        return_value={
            "owner_id": "admin",
            "document_id": "doc1"
        }
    ), patch(
        "app.services.document_service.client.remove_object",
        side_effect=RuntimeError("Storage unavailable")
    ):

        with pytest.raises(RuntimeError):

            delete_owned_document("doc1", "admin")

    assert permissions.is_revoked("doc1")

    assert permissions.get_revocation(
        "doc1"
    )["status"] == "storage_error"


def test_other_user_cannot_revoke_document():

    with patch(
        "app.services.document_service.get_document_metadata",
        return_value={
            "owner_id": "admin",
            "document_id": "doc1"
        }
    ), patch(
        "app.services.document_service.client.remove_object"
    ) as remove:

        assert not delete_owned_document("doc1", "user1")

        remove.assert_not_called()

    assert not permissions.is_revoked("doc1")


@pytest.fixture
def rag_client():

    app = FastAPI()

    app.include_router(rag.router)

    app.dependency_overrides[get_current_user] = (
        lambda: "admin"
    )

    with TestClient(app) as client:

        yield client


def test_revoked_document_not_sent_to_rag(
    rag_client,
    monkeypatch
):

    permissions.revoke_document("doc1", "admin")

    monkeypatch.setattr(
        rag,
        "list_user_documents",
        lambda username: [
            {"document_id": "doc1"}
        ]
    )

    engine = AsyncMock()

    monkeypatch.setattr(
        rag,
        "query_rag",
        engine
    )

    response = rag_client.post(
        "/query",
        json={"question": "Question de test"}
    )

    assert response.status_code == 200
    assert response.json()["sources"] == []

    engine.assert_not_called()


def test_revocation_during_generation(
    rag_client,
    monkeypatch
):

    monkeypatch.setattr(
        rag,
        "list_user_documents",
        lambda username: [
            {"document_id": "doc1"}
        ]
    )

    async def fake_query(question, document_ids):

        permissions.revoke_document(
            "doc1",
            "admin"
        )

        return {
            "success": True,
            "answer": "Contenu confidentiel",
            "sources": []
        }

    monkeypatch.setattr(
        rag,
        "query_rag",
        fake_query
    )

    response = rag_client.post(
        "/query",
        json={"question": "Question de test"}
    )

    assert response.status_code == 409

    assert (
        response.json()["detail"]["code"]
        == "PERMISSIONS_CHANGED"
    )

    assert "Contenu confidentiel" not in response.text


def test_unauthorized_source_is_rejected(
    rag_client,
    monkeypatch
):

    monkeypatch.setattr(
        rag,
        "list_user_documents",
        lambda username: [
            {"document_id": "doc1"}
        ]
    )

    monkeypatch.setattr(
        rag,
        "query_rag",
        AsyncMock(
            return_value={
                "success": True,
                "answer": "Confidential content",
                "sources": [
                    {"document_id": "private-doc"}
                ]
            }
        )
    )

    response = rag_client.post(
        "/query",
        json={"question": "Question de test"}
    )

    assert response.status_code == 502

    assert "Confidential content" not in response.text
