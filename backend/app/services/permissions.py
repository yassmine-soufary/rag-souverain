import os
import sqlite3

from pathlib import Path
from contextlib import contextmanager
from datetime import datetime, timezone


DB_PATH = Path(
    os.getenv(
        "PERMISSIONS_DB_PATH",
        str(
            Path(__file__).resolve().parents[2]
            / "data"
            / "permissions.sqlite3"
        )
    )
)


@contextmanager
def database():

    DB_PATH.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    connection = sqlite3.connect(
        DB_PATH,
        timeout=10
    )

    try:

        connection.execute("""
            CREATE TABLE IF NOT EXISTS revoked_documents (
                document_id TEXT PRIMARY KEY,
                owner_id TEXT NOT NULL,
                revoked_at TEXT NOT NULL,
                status TEXT NOT NULL
            )
        """)

        connection.execute("""CREATE TABLE IF NOT EXISTS document_grants (
            document_id TEXT NOT NULL, username TEXT NOT NULL,
            PRIMARY KEY(document_id, username)
        )""")
        yield connection

        connection.commit()

    except Exception:

        connection.rollback()
        raise

    finally:

        connection.close()


def revoke_document(document_id, owner_id):

    with database() as connection:

        connection.execute("""
            INSERT INTO revoked_documents (
                document_id,
                owner_id,
                revoked_at,
                status
            )
            VALUES (?, ?, ?, ?)
            ON CONFLICT(document_id) DO NOTHING
        """, (
            document_id,
            owner_id,
            datetime.now(timezone.utc).isoformat(),
            "pending"
        ))


def is_revoked(document_id):

    with database() as connection:

        row = connection.execute("""
            SELECT document_id
            FROM revoked_documents
            WHERE document_id = ?
        """, (document_id,)).fetchone()

        return row is not None


def get_revoked_ids():

    with database() as connection:

        rows = connection.execute("""
            SELECT document_id
            FROM revoked_documents
        """).fetchall()

        return {row[0] for row in rows}


def filter_authorized_documents(documents):

    revoked_ids = get_revoked_ids()

    return [
        document
        for document in documents
        if document["document_id"] not in revoked_ids
    ]


def get_revocation(document_id):

    with database() as connection:

        row = connection.execute("""
            SELECT document_id, owner_id, revoked_at, status
            FROM revoked_documents
            WHERE document_id = ?
        """, (document_id,)).fetchone()

        if row is None:
            return None

        return {
            "document_id": row[0],
            "owner_id": row[1],
            "revoked_at": row[2],
            "status": row[3]
        }


def update_revocation_status(document_id, status):

    if status not in (
        "pending",
        "storage_deleted",
        "storage_error"
    ):
        raise ValueError("Invalid revocation status")

    with database() as connection:

        connection.execute("""
            UPDATE revoked_documents
            SET status = ?
            WHERE document_id = ?
        """, (status, document_id))


def granted_ids(username):
    with database() as connection:
        return {row[0] for row in connection.execute("SELECT document_id FROM document_grants WHERE username = ?", (username,))}


def document_grants(document_id):
    with database() as connection:
        return [row[0] for row in connection.execute("SELECT username FROM document_grants WHERE document_id = ? ORDER BY username", (document_id,))]


def set_grant(document_id, username, allowed):
    with database() as connection:
        if allowed:
            connection.execute("INSERT OR IGNORE INTO document_grants(document_id, username) VALUES (?, ?)", (document_id, username))
        else:
            connection.execute("DELETE FROM document_grants WHERE document_id = ? AND username = ?", (document_id, username))
