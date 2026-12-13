
import os

import pytest

from dotenv import load_dotenv
from fastapi.testclient import TestClient

from app.main import app
from app.routers import documents, rag


load_dotenv()

client = TestClient(app)


@pytest.fixture(autouse=True)
def isolated_storage(monkeypatch):

    storage = {}

    def fake_upload(
        document_id,
        filename,
        content,
        owner_id,
        collection=None
    ):

        document = {
            "document_id": document_id,
            "filename": filename,
            "storage_key": document_id,
            "owner_id": owner_id,
            "collection": collection,
            "size": len(content)
        }

        storage[document_id] = document

        return document

    def fake_list(owner_id):

        return [
            {
                "document_id": document["document_id"],
                "filename": document["filename"],
                "size": document["size"]
            }

            for document in storage.values()

            if document["owner_id"] == owner_id
        ]

    async def fake_query(question, document_ids):

        return {
            "success": True,
            "answer": "Reponse RAG de test",
            "sources": []
        }

    monkeypatch.setattr(
        documents,
        "minio_upload",
        fake_upload
    )

    monkeypatch.setattr(
        documents,
        "list_user_documents",
        fake_list
    )

    monkeypatch.setattr(
        rag,
        "list_user_documents",
        fake_list
    )

    monkeypatch.setattr(
        rag,
        "query_rag",
        fake_query
    )

    return storage


def login(username="admin"):

    password = os.getenv(
        f"{username.upper()}_PASSWORD"
    )

    assert password, (
        f"Mot de passe de test absent pour {username}"
    )

    response = client.post(
        "/login",
        data={
            "username": username,
            "password": password
        }
    )

    assert response.status_code == 200, response.text

    return response.json()["access_token"]


def auth_headers(username="admin"):

    token = login(username)

    return {
        "Authorization": f"Bearer {token}"
    }


def test_health():

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_login_success():

    token = login("admin")

    assert isinstance(token, str)
    assert len(token) > 0


def test_login_failure():

    response = client.post(
        "/login",
        data={
            "username": "admin",
            "password": "incorrect-password"
        }
    )

    assert response.status_code == 401


def test_current_user():

    response = client.get(
        "/me",
        headers=auth_headers()
    )

    assert response.status_code == 200
    assert response.json()["username"] == "admin"


def test_query_without_token():

    response = client.post(
        "/query",
        json={
            "question": "C'est quoi MinIO ?"
        }
    )

    assert response.status_code == 401


def test_query_with_token():

    headers = auth_headers()

    upload = client.post(
        "/upload",
        headers=headers,
        files={
            "file": (
                "cours.txt",
                b"MinIO est un stockage objet.",
                "text/plain"
            )
        }
    )

    assert upload.status_code == 201

    response = client.post(
        "/query",
        headers=headers,
        json={
            "question": "C'est quoi MinIO ?"
        }
    )

    assert response.status_code == 200

    result = response.json()

    assert result["success"] is True
    assert result["answer"] == "Reponse RAG de test"
    assert isinstance(result["sources"], list)


def test_empty_question():

    response = client.post(
        "/query",
        headers=auth_headers(),
        json={
            "question": ""
        }
    )

    assert response.status_code == 422


def test_upload_document():

    response = client.post(
        "/upload",
        headers=auth_headers(),
        files={
            "file": (
                "test.txt",
                b"Document de test",
                "text/plain"
            )
        }
    )

    assert response.status_code == 201

    result = response.json()

    assert result["filename"] == "test.txt"
    assert "document_id" in result


def test_invalid_file():

    response = client.post(
        "/upload",
        headers=auth_headers(),
        files={
            "file": (
                "programme.exe",
                b"invalid file",
                "application/octet-stream"
            )
        }
    )

    assert response.status_code in (400, 415)


def test_documents_without_token():

    response = client.get("/documents")

    assert response.status_code == 401


def test_document_isolation():

    admin_headers = auth_headers("admin")
    user_headers = auth_headers("user1")

    upload = client.post(
        "/upload",
        headers=admin_headers,
        files={
            "file": (
                "document_prive.txt",
                b"Document confidentiel admin",
                "text/plain"
            )
        }
    )

    assert upload.status_code == 201

    document_id = upload.json()["document_id"]

    admin_response = client.get(
        "/documents",
        headers=admin_headers
    )

    assert admin_response.status_code == 200

    admin_documents = admin_response.json()["documents"]

    assert any(
        document["document_id"] == document_id
        for document in admin_documents
    )

    user_response = client.get(
        "/documents",
        headers=user_headers
    )

    assert user_response.status_code == 200

    user_documents = user_response.json()["documents"]

    assert all(
        document["document_id"] != document_id
        for document in user_documents
    )
