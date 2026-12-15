from fastapi import FastAPI
from fastapi.testclient import TestClient
from app.routers import history
from app.security import get_current_user
import pytest


@pytest.fixture
def session(tmp_path, monkeypatch):
    monkeypatch.setattr(history, "HISTORY_DB", tmp_path / "conversations.sqlite3")
    state = {"user": "user1", "scope": {"cloud", "atlas"}}

    async def allowed(username):
        return state["scope"]

    async def answer(request, username):
        return {"question": request.question, "answer": "Atlas secret", "sources": [{"document_id": "cloud", "filename": "cloud.pdf", "page": 4}]}, set(state["scope"])

    monkeypatch.setattr(history, "get_authorized_ids", allowed)
    monkeypatch.setattr(history, "answer_with_scope", answer)
    app = FastAPI()
    app.include_router(history.router)
    app.dependency_overrides[get_current_user] = lambda: state["user"]
    with TestClient(app) as client:
        yield client, state


def test_persistence_and_sources(session):
    client, _ = session
    r = client.post("/conversations/query", json={"question": "Question Atlas"})
    assert r.status_code == 200, r.text
    cid = r.json()["id"]
    assert client.get("/conversations").json()[0]["id"] == cid
    r = client.post("/conversations/query", json={"conversation_id": cid, "question": "Deuxième question"})
    assert r.status_code == 200, r.text
    messages = client.get(f"/conversations/{cid}").json()["messages"]
    assert len(messages) == 4
    assert messages[1]["sources"][0]["page"] == 4
    assert client.patch(f"/conversations/{cid}", json={"title": "Renommée"}).status_code == 200
    assert client.get("/conversations").json()[0]["title"] == "Renommée"


def test_owner_isolation_even_admin(session):
    client, state = session
    cid = client.post("/conversations/query", json={"question": "Question Atlas"}).json()["id"]
    for other in ("user2", "admin"):
        state["user"] = other
        assert client.get("/conversations").json() == []
        assert client.get(f"/conversations/{cid}").status_code == 404
        assert client.patch(f"/conversations/{cid}", json={"title": "No"}).status_code == 404
        assert client.delete(f"/conversations/{cid}").status_code == 404
        assert client.post("/conversations/query", json={"conversation_id": cid, "question": "No"}).status_code == 404


def test_revocation_masks_full_scope_not_only_citations(session):
    client, state = session
    cid = client.post("/conversations/query", json={"question": "Question Atlas"}).json()["id"]
    state["scope"] = {"cloud"}  # citation still allowed; retrieval scope no longer allowed
    result = client.get(f"/conversations/{cid}")
    assert result.status_code == 200
    assert result.json()["restricted"] is True
    assert "Atlas secret" not in result.text
    assert "Question Atlas" not in result.text
    assert client.get("/conversations").json()[0]["title"] == "Conversation protégée"


def test_delete_own_conversation(session):
    client, _ = session
    cid = client.post("/conversations/query", json={"question": "Test"}).json()["id"]
    assert client.delete(f"/conversations/{cid}").status_code == 204
    assert client.get(f"/conversations/{cid}").status_code == 404
    assert client.get("/conversations").json() == []
