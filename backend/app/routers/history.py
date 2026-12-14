import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from app.security import get_current_user
from app.schemas import QueryRequest
from app.services.permissions import DB_PATH
from app.routers.rag import answer_with_scope, get_authorized_ids

router = APIRouter(prefix="/conversations", tags=["History"])
HISTORY_DB = DB_PATH.with_name("conversations.sqlite3")
MAX_CONVERSATIONS = 100
MAX_TURNS = 100


class HistoryQuery(QueryRequest):
    conversation_id: str | None = Field(default=None, max_length=64)


class RenameRequest(BaseModel):
    title: str = Field(min_length=1, max_length=120)


def now():
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def db():
    HISTORY_DB.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(HISTORY_DB, timeout=10)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("""CREATE TABLE IF NOT EXISTS conversations (
            id TEXT PRIMARY KEY, username TEXT NOT NULL, title TEXT,
            updated_at TEXT NOT NULL)""")
        conn.execute("""CREATE TABLE IF NOT EXISTS conversation_turns (
            id INTEGER PRIMARY KEY, conversation_id TEXT NOT NULL
                REFERENCES conversations(id) ON DELETE CASCADE,
            question TEXT NOT NULL, answer TEXT NOT NULL,
            sources TEXT NOT NULL, scope TEXT NOT NULL)""")
        conn.execute("CREATE INDEX IF NOT EXISTS history_owner ON conversations(username, updated_at)")
        conn.execute("CREATE INDEX IF NOT EXISTS history_turns ON conversation_turns(conversation_id, id)")
        yield conn
        conn.commit()
    except sqlite3.Error as exc:
        conn.rollback()
        raise HTTPException(503, "Historique temporairement indisponible") from exc
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def owned(conn, cid, username):
    row = conn.execute("SELECT * FROM conversations WHERE id=? AND username=?", (cid, username)).fetchone()
    if row is None:
        raise HTTPException(404, "Conversation introuvable")
    return row


def turns(conn, cid):
    return conn.execute("SELECT question, answer, sources, scope FROM conversation_turns WHERE conversation_id=? ORDER BY id", (cid,)).fetchall()


def visible(row, allowed):
    # Use the entire retrieval scope, not just citations: uncited text can also
    # depend on retrieved documents. Fail closed for corrupt stored scope.
    try:
        scope = json.loads(row["scope"])
        return isinstance(scope, list) and all(isinstance(x, str) for x in scope) and set(scope).issubset(allowed)
    except (ValueError, TypeError):
        return False


def serialize(row, rows, allowed, detail=False):
    blocked = any(not visible(turn, allowed) for turn in rows)
    title = "Conversation protégée" if blocked else (row["title"] or (rows[0]["question"][:75] if rows else "Nouvelle conversation"))
    result = {"id": row["id"], "title": title, "updated_at": row["updated_at"], "restricted": blocked}
    if detail:
        messages = []
        for turn in rows:
            if not visible(turn, allowed):
                messages.append({"role": "assistant", "content": "Réponse et question masquées : les autorisations documentaires ont changé.", "sources": [], "isError": True})
                continue
            messages.append({"role": "user", "content": turn["question"]})
            messages.append({"role": "assistant", "content": turn["answer"], "sources": json.loads(turn["sources"])})
        result["messages"] = messages
    return result


def list_owned(username, allowed):
    with db() as conn:
        rows = conn.execute("SELECT * FROM conversations WHERE username=? ORDER BY updated_at DESC", (username,)).fetchall()
        return [serialize(row, turns(conn, row["id"]), allowed) for row in rows]


def read_owned(cid, username, allowed):
    with db() as conn:
        return serialize(owned(conn, cid, username), turns(conn, cid), allowed, detail=True)


def check_capacity(cid, username):
    with db() as conn:
        if cid:
            owned(conn, cid, username)
            if conn.execute("SELECT COUNT(*) FROM conversation_turns WHERE conversation_id=?", (cid,)).fetchone()[0] >= MAX_TURNS:
                raise HTTPException(409, "Conversation pleine : créez une nouvelle discussion")
        elif conn.execute("SELECT COUNT(*) FROM conversations WHERE username=?", (username,)).fetchone()[0] >= MAX_CONVERSATIONS:
            raise HTTPException(409, "Limite de 100 conversations atteinte")


def append_turn(cid, username, result, scope):
    with db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        if not cid:
            if conn.execute("SELECT COUNT(*) FROM conversations WHERE username=?", (username,)).fetchone()[0] >= MAX_CONVERSATIONS:
                raise HTTPException(409, "Limite de 100 conversations atteinte")
            cid = uuid4().hex
            conn.execute("INSERT INTO conversations(id,username,updated_at) VALUES(?,?,?)", (cid, username, now()))
        else:
            owned(conn, cid, username)
            if conn.execute("SELECT COUNT(*) FROM conversation_turns WHERE conversation_id=?", (cid,)).fetchone()[0] >= MAX_TURNS:
                raise HTTPException(409, "Conversation pleine")
        conn.execute("INSERT INTO conversation_turns(conversation_id,question,answer,sources,scope) VALUES(?,?,?,?,?)", (cid, result["question"], result["answer"], json.dumps(result["sources"], ensure_ascii=False), json.dumps(sorted(scope))))
        conn.execute("UPDATE conversations SET updated_at=? WHERE id=? AND username=?", (now(), cid, username))
        return cid


@router.get("")
async def list_history(response: Response, username: str = Depends(get_current_user)):
    response.headers["Cache-Control"] = "no-store"
    allowed = await get_authorized_ids(username)
    return await run_in_threadpool(list_owned, username, allowed)


@router.post("/query")
async def history_query(request: HistoryQuery, response: Response, username: str = Depends(get_current_user)):
    response.headers["Cache-Control"] = "no-store"
    await run_in_threadpool(check_capacity, request.conversation_id, username)
    result, scope = await answer_with_scope(request, username)
    cid = await run_in_threadpool(append_turn, request.conversation_id, username, result, scope)
    allowed = await get_authorized_ids(username)
    return await run_in_threadpool(read_owned, cid, username, allowed)


@router.get("/{cid}")
async def get_history(cid: str, response: Response, username: str = Depends(get_current_user)):
    response.headers["Cache-Control"] = "no-store"
    # Reject foreign IDs before touching the storage service.
    await run_in_threadpool(check_owner, cid, username)
    allowed = await get_authorized_ids(username)
    return await run_in_threadpool(read_owned, cid, username, allowed)


def check_owner(cid, username):
    with db() as conn:
        owned(conn, cid, username)


@router.patch("/{cid}")
def rename_history(cid: str, request: RenameRequest, response: Response, username: str = Depends(get_current_user)):
    response.headers["Cache-Control"] = "no-store"
    title = request.title.strip()
    if not title:
        raise HTTPException(400, "Titre vide")
    with db() as conn:
        owned(conn, cid, username)
        conn.execute("UPDATE conversations SET title=?, updated_at=? WHERE id=? AND username=?", (title, now(), cid, username))
    return {"success": True}


@router.delete("/{cid}")
def delete_history(cid: str, username: str = Depends(get_current_user)):
    with db() as conn:
        owned(conn, cid, username)
        conn.execute("DELETE FROM conversations WHERE id=? AND username=?", (cid, username))
    return Response(status_code=204, headers={"Cache-Control": "no-store"})
