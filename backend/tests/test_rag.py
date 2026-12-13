
from unittest.mock import AsyncMock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.routers.rag import router
from app.security import get_current_user


app = FastAPI()

app.include_router(router)

client = TestClient(app)


def test_query_without_authentication():

    response = client.post(
        "/query",
        json={"question": "Bonjour"}
    )

    assert response.status_code == 401


def test_query_without_documents():

    app.dependency_overrides[get_current_user] = (
        lambda: "user1"
    )

    try:

        with patch(
            "app.routers.rag.list_user_documents",
            return_value=[]
        ):

            response = client.post(
                "/query",
                json={"question": "Bonjour"}
            )

            assert response.status_code == 200
            assert response.json()["success"] is True
            assert response.json()["sources"] == []

    finally:

        app.dependency_overrides.clear()


def test_query_with_authorized_documents():

    app.dependency_overrides[get_current_user] = (
        lambda: "admin"
    )

    documents = [
        {
            "document_id": "doc_admin",
            "filename": "cours.pdf"
        }
    ]

    rag_response = {
        "success": True,
        "answer": "Reponse de test",
        "sources": [
            {
                "document_id": "doc_admin",
                "filename": "cours.pdf",
                "page_start": 1,
                "page_end": 2
            }
        ]
    }

    try:

        with patch(
            "app.routers.rag.list_user_documents",
            return_value=documents
        ), patch(
            "app.routers.rag.query_rag",
            new_callable=AsyncMock,
            return_value=rag_response
        ) as mock_rag:

            response = client.post(
                "/query",
                json={
                    "question": "Resume ce document"
                }
            )

            assert response.status_code == 200

            assert (
                response.json()["answer"]
                == "Reponse de test"
            )

            mock_rag.assert_awaited_once_with(
                question="Resume ce document",
                document_ids=["doc_admin"]
            )

    finally:

        app.dependency_overrides.clear()


def test_empty_question():

    app.dependency_overrides[get_current_user] = (
        lambda: "admin"
    )

    try:

        response = client.post(
            "/query",
            json={"question": ""}
        )

        assert response.status_code == 422

    finally:

        app.dependency_overrides.clear()


def test_user_cannot_choose_document_ids():

    app.dependency_overrides[get_current_user] = (
        lambda: "user1"
    )

    try:

        with patch(
            "app.routers.rag.list_user_documents",
            return_value=[
                {"document_id": "doc_user1"}
            ]
        ), patch(
            "app.routers.rag.query_rag",
            new_callable=AsyncMock,
            return_value={
                "success": True,
                "answer": "Reponse autorisee",
                "sources": []
            }
        ) as mock_rag:

            response = client.post(
                "/query",
                json={
                    "question": "Bonjour",
                    "document_ids": ["doc_admin"]
                }
            )

            assert response.status_code == 200

            mock_rag.assert_awaited_once_with(
                question="Bonjour",
                document_ids=["doc_user1"]
            )

    finally:

        app.dependency_overrides.clear()
