import os

import pytest
from fastapi.testclient import TestClient

os.environ.setdefault("JWT_SECRET_KEY", "secret-pour-tests-uniquement")
os.environ["ADMIN_PASSWORD"] = "AdminTest123!"
os.environ["USER1_PASSWORD"] = "UserTest123!"

from app.main import app
from app.routers import documents

client = TestClient(app)


@pytest.fixture(autouse=True)
def isolated_storage(tmp_path, monkeypatch):
    monkeypatch.setattr(documents, "UPLOAD_DIR", tmp_path)


def get_headers(username="admin", password="AdminTest123!"):
    response = client.post(
        "/login",
        data={
            "username": username,
            "password": password
        }
    )

    assert response.status_code == 200

    token = response.json()["access_token"]

    return {"Authorization": f"Bearer {token}"}


def test_health():
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_login_success():
    headers = get_headers()

    assert "Authorization" in headers


def test_login_failure():
    response = client.post(
        "/login",
        data={
            "username": "admin",
            "password": "incorrect"
        }
    )

    assert response.status_code == 401


def test_current_user():
    response = client.get(
        "/me",
        headers=get_headers()
    )

    assert response.status_code == 200
    assert response.json()["username"] == "admin"


def test_query_without_token():
    response = client.post(
        "/query",
        json={"question": "Bonjour"}
    )

    assert response.status_code == 401


def test_query_with_token():
    response = client.post(
        "/query",
        json={"question": "Bonjour"},
        headers=get_headers()
    )

    assert response.status_code == 200
    assert "answer" in response.json()


def test_empty_question():
    response = client.post(
        "/query",
        json={"question": ""},
        headers=get_headers()
    )

    assert response.status_code == 422


def test_upload_document():
    response = client.post(
        "/upload",
        files={
            "file": (
                "test.txt",
                b"Document de test",
                "text/plain"
            )
        },
        headers=get_headers()
    )

    assert response.status_code == 201
    assert response.json()["filename"] == "test.txt"


def test_invalid_file():
    response = client.post(
        "/upload",
        files={
            "file": (
                "test.exe",
                b"Invalid file",
                "application/octet-stream"
            )
        },
        headers=get_headers()
    )

    assert response.status_code == 400


def test_documents_without_token():
    response = client.get("/documents")

    assert response.status_code == 401


def test_document_isolation():
    admin_headers = get_headers()

    user_headers = get_headers(
        "user1",
        "UserTest123!"
    )

    upload = client.post(
        "/upload",
        files={
            "file": (
                "admin_private.txt",
                b"Document prive",
                "text/plain"
            )
        },
        headers=admin_headers
    )

    assert upload.status_code == 201

    admin_documents = client.get(
        "/documents",
        headers=admin_headers
    )

    user_documents = client.get(
        "/documents",
        headers=user_headers
    )

    assert admin_documents.status_code == 200
    assert user_documents.status_code == 200

    assert admin_documents.json()["total"] == 1
    assert user_documents.json()["total"] == 0