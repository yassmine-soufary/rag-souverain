"""Persistent document revision registry for the RAG engine.

The registry tracks accepted document revisions and synchronization
states independently of the vector database.

Importing this module must not create a database or load external
services.
"""

import json
import re
import sqlite3

from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Iterator
from uuid import UUID


class DocumentStatus(str, Enum):
    """Internal document synchronization states."""

    PENDING_INDEX = "pending_index"
    INDEXED = "indexed"
    PENDING_DELETE = "pending_delete"
    DELETED = "deleted"

    @property
    def api_status(self) -> str:
        """Return the public inventory status."""

        if self in (
            DocumentStatus.PENDING_INDEX,
            DocumentStatus.PENDING_DELETE,
        ):
            return "pending"

        return self.value

    @property
    def is_searchable(self) -> bool:
        """Return whether this state is eligible for retrieval."""

        return self is DocumentStatus.INDEXED


@dataclass(frozen=True, slots=True)
class RegistryRecord:
    """Immutable snapshot of a document registry entry."""

    document_id: str
    revision: int
    fingerprint: str | None
    payload_hash: str | None
    status: DocumentStatus
    chunk_ids: tuple[str, ...]
    created_at: str
    updated_at: str

    @property
    def chunk_count(self) -> int:
        """Return the number of expected chunks."""

        return len(self.chunk_ids)

    @property
    def api_status(self) -> str:
        """Return the public synchronization status."""

        return self.status.api_status

    @property
    def is_searchable(self) -> bool:
        """Return whether the record is eligible for retrieval."""

        return self.status.is_searchable


class RegistryError(RuntimeError):
    """Base exception for registry failures."""


class RegistryStorageError(RegistryError):
    """A persistent storage operation failed."""


class RegistryNotInitializedError(RegistryError):
    """The registry has not been initialized."""


class RegistrySchemaError(RegistryError):
    """The registry schema is invalid or unsupported."""


class RegistryStateError(RegistryError):
    """An invalid registry state or transition was detected."""


class RevisionError(RegistryError):
    """Base exception for document revision errors."""

    code = "REVISION_ERROR"

    def __init__(
        self,
        document_id: str,
        received_revision: int,
        current_revision: int,
        message: str,
    ) -> None:

        self.document_id = document_id
        self.received_revision = received_revision
        self.current_revision = current_revision

        super().__init__(message)


class StaleRevisionError(RevisionError):
    """The received revision is older than the accepted revision."""

    code = "STALE_REVISION"

    def __init__(
        self,
        document_id: str,
        received_revision: int,
        current_revision: int,
    ) -> None:

        super().__init__(
            document_id=document_id,
            received_revision=received_revision,
            current_revision=current_revision,
            message="The received document revision is stale.",
        )


class RevisionConflictError(RevisionError):
    """The same revision represents a different operation or payload."""

    code = "REVISION_CONFLICT"

    def __init__(
        self,
        document_id: str,
        received_revision: int,
        current_revision: int,
    ) -> None:

        super().__init__(
            document_id=document_id,
            received_revision=received_revision,
            current_revision=current_revision,
            message="The document revision conflicts with the accepted operation.",
        )


SCHEMA_VERSION = 1

MAX_SQLITE_INTEGER = 2**63 - 1

BUSY_TIMEOUT_MS = 5000


CREATE_REGISTRY_TABLE_SQL = """
CREATE TABLE document_registry (
    document_id TEXT PRIMARY KEY NOT NULL
        CHECK (length(trim(document_id)) > 0),

    revision INTEGER NOT NULL
        CHECK (revision >= 1),

    fingerprint TEXT,

    payload_hash TEXT,

    status TEXT NOT NULL
        CHECK (
            status IN (
                'pending_index',
                'indexed',
                'pending_delete',
                'deleted'
            )
        ),

    chunk_ids_json TEXT NOT NULL
        CHECK (
            json_valid(chunk_ids_json)
            AND json_type(chunk_ids_json) = 'array'
        ),

    chunk_count INTEGER NOT NULL
        CHECK (
            chunk_count >= 0
            AND chunk_count = json_array_length(chunk_ids_json)
        ),

    created_at TEXT NOT NULL
        CHECK (length(created_at) > 0),

    updated_at TEXT NOT NULL
        CHECK (length(updated_at) > 0),

    CHECK (
        fingerprint IS NULL
        OR (
            length(fingerprint) = 64
            AND fingerprint NOT GLOB '*[^0-9a-f]*'
        )
    ),

    CHECK (
        payload_hash IS NULL
        OR (
            length(payload_hash) = 64
            AND payload_hash NOT GLOB '*[^0-9a-f]*'
        )
    ),

    CHECK (
        (
            status IN ('pending_index', 'indexed')
            AND fingerprint IS NOT NULL
            AND payload_hash IS NOT NULL
            AND chunk_count >= 1
        )
        OR
        (
            status IN ('pending_delete', 'deleted')
            AND fingerprint IS NULL
            AND payload_hash IS NULL
            AND chunk_count = 0
        )
    )
) STRICT
"""



def compute_payload_hash(
    chunks: list[dict],
) -> str:
    """Compute a deterministic SHA-256 hash of chunk payloads.

    Object key order is ignored.
    Array order and all payload values are preserved.

    The ingestion fingerprint and document revision
    are intentionally excluded from this hash.

    The input must contain validated JSON-compatible
    chunk payloads.
    """

    import hashlib
    import math

    if not isinstance(chunks, list) or not chunks:
        raise ValueError(
            "Chunks must be a non-empty list."
        )

    if any(
        not isinstance(chunk, dict) or not chunk
        for chunk in chunks
    ):
        raise ValueError(
            "Each chunk must be a non-empty dictionary."
        )

    def validate_json_value(value):

        if value is None:
            return

        if type(value) in (str, bool, int):
            return

        if type(value) is float:

            if not math.isfinite(value):
                raise ValueError(
                    "Non-finite JSON number."
                )

            return

        if isinstance(value, list):

            for item in value:
                validate_json_value(item)

            return

        if isinstance(value, dict):

            for key, item in value.items():

                if not isinstance(key, str):
                    raise ValueError(
                        "JSON object keys must be strings."
                    )

                validate_json_value(item)

            return

        raise ValueError(
            "Unsupported JSON payload value."
        )

    try:

        validate_json_value(chunks)

        canonical = json.dumps(
            chunks,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )

        encoded = canonical.encode("utf-8")

    except (
        TypeError,
        ValueError,
        UnicodeError,
        RecursionError,
    ) as exc:

        raise ValueError(
            "Invalid chunk payload for hashing."
        ) from exc

    return hashlib.sha256(encoded).hexdigest()


class DocumentRegistry:
    """Persistent SQLite document revision registry."""

    def __init__(
        self,
        db_path: str | Path | None = None,
    ) -> None:

        if db_path is None:

            from rag.config import RAG_STATE_DB

            db_path = RAG_STATE_DB

        if str(db_path) == ":memory:":
            raise ValueError(
                "DocumentRegistry requires a persistent database path"
            )

        self.db_path = Path(
            db_path
        ).expanduser().resolve()

    @contextmanager
    def _connect(
        self,
        *,
        create: bool = False,
    ) -> Iterator[sqlite3.Connection]:
        """Open and close an isolated SQLite connection."""

        connection = None

        try:

            mode = "rwc" if create else "rw"

            uri = self.db_path.as_uri() + "?mode=" + mode

            connection = sqlite3.connect(
                uri,
                uri=True,
                timeout=BUSY_TIMEOUT_MS / 1000,
                isolation_level=None,
            )

            connection.row_factory = sqlite3.Row

            connection.execute(
                f"PRAGMA busy_timeout = {BUSY_TIMEOUT_MS}"
            )

            connection.execute(
                "PRAGMA foreign_keys = ON"
            )

            connection.execute(
                "PRAGMA synchronous = FULL"
            )

            yield connection

        except sqlite3.Error as exc:

            raise RegistryStorageError(
                "SQLite registry operation failed."
            ) from exc

        finally:

            if connection is not None:
                connection.close()

    @contextmanager
    def _transaction(
        self,
        connection: sqlite3.Connection,
    ) -> Iterator[sqlite3.Connection]:
        """Execute an atomic write transaction."""

        connection.execute("BEGIN IMMEDIATE")

        try:

            yield connection

            connection.commit()

        except BaseException:

            if connection.in_transaction:
                connection.rollback()

            raise

    def _validate_schema(
        self,
        connection: sqlite3.Connection,
    ) -> None:
        """Reject an incompatible registry schema."""

        version = connection.execute(
            "PRAGMA user_version"
        ).fetchone()[0]

        if version != SCHEMA_VERSION:

            raise RegistrySchemaError(
                f"Unsupported registry schema version: {version}"
            )

        columns = connection.execute(
            "PRAGMA table_info(document_registry)"
        ).fetchall()

        actual_columns = tuple(
            (row["name"], row["type"], row["notnull"], row["pk"])
            for row in columns
        )

        expected_columns = (
            ("document_id", "TEXT", 1, 1),
            ("revision", "INTEGER", 1, 0),
            ("fingerprint", "TEXT", 0, 0),
            ("payload_hash", "TEXT", 0, 0),
            ("status", "TEXT", 1, 0),
            ("chunk_ids_json", "TEXT", 1, 0),
            ("chunk_count", "INTEGER", 1, 0),
            ("created_at", "TEXT", 1, 0),
            ("updated_at", "TEXT", 1, 0),
        )

        if actual_columns != expected_columns:

            raise RegistrySchemaError(
                "Invalid document registry table structure."
            )

        tables = connection.execute(
            "PRAGMA table_list"
        ).fetchall()

        registry_tables = [
            row for row in tables
            if row["schema"] == "main"
            and row["name"] == "document_registry"
        ]

        if (
            len(registry_tables) != 1
            or registry_tables[0]["type"] != "table"
            or registry_tables[0]["strict"] != 1
        ):

            raise RegistrySchemaError(
                "The document registry must be a STRICT table."
            )

    def initialize(self) -> None:
        """Explicitly initialize or validate the registry."""

        try:

            self.db_path.parent.mkdir(
                parents=True,
                exist_ok=True,
            )

        except OSError as exc:

            raise RegistryStorageError(
                "Unable to create the registry directory."
            ) from exc

        with self._connect(create=True) as connection:

            with self._transaction(connection):

                version = connection.execute(
                    "PRAGMA user_version"
                ).fetchone()[0]

                if version == 0:

                    existing_objects = connection.execute(
                        """
                        SELECT name
                        FROM sqlite_master
                        WHERE name NOT LIKE 'sqlite_%'
                        """
                    ).fetchall()

                    if existing_objects:

                        raise RegistrySchemaError(
                            "Unversioned database is not empty."
                        )

                    connection.execute(
                        CREATE_REGISTRY_TABLE_SQL
                    )

                    connection.execute(
                        f"PRAGMA user_version = {SCHEMA_VERSION}"
                    )

                self._validate_schema(connection)

            journal_mode = connection.execute(
                "PRAGMA journal_mode = WAL"
            ).fetchone()[0]

            if journal_mode.lower() != "wal":

                raise RegistryStorageError(
                    "Unable to enable SQLite WAL mode."
                )

    @contextmanager
    def _open_existing(
        self,
    ) -> Iterator[sqlite3.Connection]:
        """Open an initialized registry without creating a file."""

        if not self.db_path.is_file():

            raise RegistryNotInitializedError(
                "The document registry has not been initialized."
            )

        with self._connect() as connection:

            self._validate_schema(connection)

            yield connection

    @staticmethod
    def _validate_document_id(
        document_id: str,
    ) -> None:
        """Validate a document identifier."""

        if (
            not isinstance(document_id, str)
            or not document_id.strip()
            or chr(0) in document_id
        ):
            raise ValueError(
                "document_id must be a non-empty string"
            )

    @staticmethod
    def _row_to_record(
        row: sqlite3.Row,
    ) -> RegistryRecord:
        """Convert and validate a persistent registry row."""

        try:

            document_id = row["document_id"]

            DocumentRegistry._validate_document_id(
                document_id
            )

            revision = row["revision"]

            if type(revision) is not int or revision < 1:
                raise ValueError("Invalid revision")

            status = DocumentStatus(row["status"])

            fingerprint = row["fingerprint"]

            payload_hash = row["payload_hash"]

            chunk_ids = json.loads(
                row["chunk_ids_json"]
            )

            if not isinstance(chunk_ids, list):
                raise ValueError("Invalid chunk IDs array")

            for chunk_id in chunk_ids:

                if not isinstance(chunk_id, str):
                    raise ValueError("Invalid chunk ID type")

                if str(UUID(chunk_id)) != chunk_id:
                    raise ValueError(
                        "Non-canonical chunk UUID"
                    )

            if len(chunk_ids) != len(set(chunk_ids)):
                raise ValueError("Duplicate chunk IDs")

            chunk_count = row["chunk_count"]

            if (
                type(chunk_count) is not int
                or chunk_count != len(chunk_ids)
            ):
                raise ValueError("Invalid chunk count")

            if status in (
                DocumentStatus.PENDING_INDEX,
                DocumentStatus.INDEXED,
            ):

                for digest in (
                    fingerprint,
                    payload_hash,
                ):

                    if (
                        not isinstance(digest, str)
                        or re.fullmatch(
                            r"[0-9a-f]{64}",
                            digest,
                        ) is None
                    ):
                        raise ValueError(
                            "Invalid SHA-256 digest"
                        )

                if not chunk_ids:
                    raise ValueError(
                        "Index state requires chunks"
                    )

            else:

                if (
                    fingerprint is not None
                    or payload_hash is not None
                    or chunk_ids
                ):
                    raise ValueError(
                        "Invalid deletion state"
                    )

            created_at = row["created_at"]

            updated_at = row["updated_at"]

            for timestamp in (
                created_at,
                updated_at,
            ):

                if (
                    not isinstance(timestamp, str)
                    or not timestamp.strip()
                ):
                    raise ValueError(
                        "Invalid registry timestamp"
                    )

            return RegistryRecord(
                document_id=document_id,
                revision=revision,
                fingerprint=fingerprint,
                payload_hash=payload_hash,
                status=status,
                chunk_ids=tuple(chunk_ids),
                created_at=created_at,
                updated_at=updated_at,
            )

        except (
            ValueError,
            TypeError,
            KeyError,
            IndexError,
        ) as exc:

            raise RegistryStateError(
                "Invalid persistent registry record."
            ) from exc

    def _get_record(
        self,
        connection: sqlite3.Connection,
        document_id: str,
    ) -> RegistryRecord | None:
        """Read a document using an existing connection."""

        self._validate_document_id(document_id)

        row = connection.execute(
            """
            SELECT *
            FROM document_registry
            WHERE document_id = ?
            """,
            (document_id,),
        ).fetchone()

        if row is None:
            return None

        return self._row_to_record(row)

    def get_document(
        self,
        document_id: str,
    ) -> RegistryRecord | None:
        """Return a document snapshot or None."""

        self._validate_document_id(document_id)

        with self._open_existing() as connection:

            return self._get_record(
                connection,
                document_id,
            )

    def list_documents(
        self,
    ) -> list[RegistryRecord]:
        """Return all documents, including tombstones."""

        with self._open_existing() as connection:

            rows = connection.execute(
                """
                SELECT *
                FROM document_registry
                ORDER BY document_id
                """
            ).fetchall()

            return [
                self._row_to_record(row)
                for row in rows
            ]

    def get_searchable_documents(
        self,
        document_ids: list[str],
    ) -> list[RegistryRecord]:
        """Return indexed records within the allowed scope."""

        if not isinstance(document_ids, list):
            raise ValueError(
                "document_ids must be a list"
            )

        for document_id in document_ids:

            self._validate_document_id(document_id)

        unique_ids = list(
            dict.fromkeys(document_ids)
        )

        records = []

        with self._open_existing() as connection:

            connection.execute("BEGIN")

            try:

                for document_id in unique_ids:

                    record = self._get_record(
                        connection,
                        document_id,
                    )

                    if (
                        record is not None
                        and record.is_searchable
                    ):
                        records.append(record)

                connection.commit()

            except BaseException:

                if connection.in_transaction:
                    connection.rollback()

                raise

        return records

    @staticmethod
    def _validate_revision(revision: int) -> None:
        """Validate a revision compatible with SQLite."""

        if (
            type(revision) is not int
            or revision < 1
            or revision > MAX_SQLITE_INTEGER
        ):
            raise ValueError(
                "revision must be a positive SQLite integer"
            )

    @staticmethod
    def _normalize_digest(
        value: str,
        field_name: str,
    ) -> str:
        """Validate and normalize a SHA-256 digest."""

        if (
            not isinstance(value, str)
            or re.fullmatch(
                r"[0-9a-fA-F]{64}",
                value,
            ) is None
        ):
            raise ValueError(
                f"{field_name} must be a valid SHA-256 digest"
            )

        return value.lower()

    @staticmethod
    def _validate_chunk_ids(
        chunk_ids: list[str],
    ) -> tuple[str, ...]:
        """Validate expected chunk identifiers."""

        if not isinstance(chunk_ids, list) or not chunk_ids:
            raise ValueError(
                "chunk_ids must be a non-empty list"
            )

        seen = set()

        for chunk_id in chunk_ids:

            if not isinstance(chunk_id, str):
                raise ValueError(
                    "chunk_id must be a string"
                )

            try:

                parsed = UUID(chunk_id)

            except ValueError as exc:

                raise ValueError(
                    "chunk_id must be a valid UUID"
                ) from exc

            if str(parsed) != chunk_id:
                raise ValueError(
                    "chunk_id must use canonical UUID format"
                )

            if chunk_id in seen:
                raise ValueError(
                    "Duplicate chunk IDs"
                )

            seen.add(chunk_id)

        return tuple(chunk_ids)

    def _validate_index_input(
        self,
        document_id: str,
        revision: int,
        fingerprint: str,
        payload_hash: str,
        chunk_ids: list[str],
    ) -> tuple[str, str, tuple[str, ...]]:
        """Validate an incoming index operation."""

        self._validate_document_id(document_id)

        self._validate_revision(revision)

        fingerprint = self._normalize_digest(
            fingerprint,
            "fingerprint",
        )

        payload_hash = self._normalize_digest(
            payload_hash,
            "payload_hash",
        )

        validated_ids = self._validate_chunk_ids(
            chunk_ids
        )

        return (
            fingerprint,
            payload_hash,
            validated_ids,
        )

    def _validate_delete_input(
        self,
        document_id: str,
        revision: int,
    ) -> None:
        """Validate an incoming deletion operation."""

        self._validate_document_id(document_id)

        self._validate_revision(revision)

    @staticmethod
    def _check_revision(
        current: RegistryRecord | None,
        document_id: str,
        revision: int,
        *,
        operation: str,
        fingerprint: str | None = None,
        payload_hash: str | None = None,
        chunk_ids: tuple[str, ...] = (),
    ) -> bool:
        """Return True for an identical accepted revision.

        Return False for a new revision.

        Raise a revision error for stale or conflicting requests.

        Callers must validate inputs and perform this check
        inside the same write transaction as the state update.
        """

        if operation not in ("index", "delete"):
            raise ValueError("Invalid registry operation")

        if current is None:
            return False

        if current.document_id != document_id:
            raise RegistryStateError(
                "Registry document identity mismatch."
            )

        if revision < current.revision:

            raise StaleRevisionError(
                document_id=document_id,
                received_revision=revision,
                current_revision=current.revision,
            )

        if revision > current.revision:
            return False

        if operation == "index":

            identical = (
                current.status in (
                    DocumentStatus.PENDING_INDEX,
                    DocumentStatus.INDEXED,
                )
                and current.fingerprint == fingerprint
                and current.payload_hash == payload_hash
                and current.chunk_ids == chunk_ids
            )

        else:

            identical = current.status in (
                DocumentStatus.PENDING_DELETE,
                DocumentStatus.DELETED,
            )

        if not identical:

            raise RevisionConflictError(
                document_id=document_id,
                received_revision=revision,
                current_revision=current.revision,
            )

        return True

    def _save_pending_record(
        self,
        connection: sqlite3.Connection,
        document_id: str,
        revision: int,
        *,
        status: DocumentStatus,
        fingerprint: str | None,
        payload_hash: str | None,
        chunk_ids: tuple[str, ...],
    ) -> RegistryRecord:
        """Persist an accepted pending operation.

        Must be called inside an active write transaction
        after validation and revision comparison.
        """

        if not connection.in_transaction:
            raise RegistryStateError(
                "A write transaction is required."
            )

        if status not in (
            DocumentStatus.PENDING_INDEX,
            DocumentStatus.PENDING_DELETE,
        ):
            raise RegistryStateError(
                "Expected a pending document status."
            )

        timestamp = datetime.now(
            timezone.utc
        ).isoformat(timespec="microseconds")

        chunk_ids_json = json.dumps(
            list(chunk_ids),
            ensure_ascii=False,
            separators=(",", ":"),
        )

        cursor = connection.execute(
            """
            INSERT INTO document_registry (
                document_id,
                revision,
                fingerprint,
                payload_hash,
                status,
                chunk_ids_json,
                chunk_count,
                created_at,
                updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(document_id) DO UPDATE SET
                revision = excluded.revision,
                fingerprint = excluded.fingerprint,
                payload_hash = excluded.payload_hash,
                status = excluded.status,
                chunk_ids_json = excluded.chunk_ids_json,
                chunk_count = excluded.chunk_count,
                updated_at = excluded.updated_at
            WHERE excluded.revision > document_registry.revision
            """,
            (
                document_id,
                revision,
                fingerprint,
                payload_hash,
                status.value,
                chunk_ids_json,
                len(chunk_ids),
                timestamp,
                timestamp,
            ),
        )

        if cursor.rowcount != 1:
            raise RegistryStateError(
                "The pending operation was not persisted."
            )

        record = self._get_record(
            connection,
            document_id,
        )

        if (
            record is None
            or record.revision != revision
            or record.status is not status
            or record.fingerprint != fingerprint
            or record.payload_hash != payload_hash
            or record.chunk_ids != chunk_ids
        ):
            raise RegistryStateError(
                "The persisted operation is inconsistent."
            )

        return record

    def begin_index(
        self,
        document_id: str,
        revision: int,
        fingerprint: str,
        payload_hash: str,
        chunk_ids: list[str],
    ) -> RegistryRecord:
        """Accept an index operation transactionally.

        New revisions become pending_index.

        Identical revisions return the existing record.

        No Qdrant operation is performed here.
        """

        (
            fingerprint,
            payload_hash,
            validated_ids,
        ) = self._validate_index_input(
            document_id,
            revision,
            fingerprint,
            payload_hash,
            chunk_ids,
        )

        with self._open_existing() as connection:

            with self._transaction(connection):

                current = self._get_record(
                    connection,
                    document_id,
                )

                identical = self._check_revision(
                    current,
                    document_id,
                    revision,
                    operation="index",
                    fingerprint=fingerprint,
                    payload_hash=payload_hash,
                    chunk_ids=validated_ids,
                )

                if identical:

                    if current is None:
                        raise RegistryStateError(
                            "Missing accepted registry record."
                        )

                    return current

                return self._save_pending_record(
                    connection,
                    document_id,
                    revision,
                    status=DocumentStatus.PENDING_INDEX,
                    fingerprint=fingerprint,
                    payload_hash=payload_hash,
                    chunk_ids=validated_ids,
                )

    def begin_delete(
        self,
        document_id: str,
        revision: int,
    ) -> RegistryRecord:
        """Accept a delete operation transactionally.

        New revisions become pending_delete.

        Identical revisions return the existing record.

        No Qdrant operation is performed here.
        """

        self._validate_delete_input(
            document_id,
            revision,
        )

        with self._open_existing() as connection:

            with self._transaction(connection):

                current = self._get_record(
                    connection,
                    document_id,
                )

                identical = self._check_revision(
                    current,
                    document_id,
                    revision,
                    operation="delete",
                )

                if identical:

                    if current is None:
                        raise RegistryStateError(
                            "Missing accepted registry record."
                        )

                    return current

                return self._save_pending_record(
                    connection,
                    document_id,
                    revision,
                    status=DocumentStatus.PENDING_DELETE,
                    fingerprint=None,
                    payload_hash=None,
                    chunk_ids=(),
                )

    def finalize_index(
        self,
        document_id: str,
        revision: int,
        fingerprint: str,
        payload_hash: str,
    ) -> RegistryRecord:
        """Finalize an already accepted index operation.

        The caller must verify Qdrant consistency before
        calling this method.

        Identical completed operations are returned
        without performing another database update.
        """

        self._validate_document_id(document_id)

        self._validate_revision(revision)

        fingerprint = self._normalize_digest(
            fingerprint,
            "fingerprint",
        )

        payload_hash = self._normalize_digest(
            payload_hash,
            "payload_hash",
        )

        with self._open_existing() as connection:

            with self._transaction(connection):

                current = self._get_record(
                    connection,
                    document_id,
                )

                if current is None:
                    raise RegistryStateError(
                        "No accepted index operation exists."
                    )

                identical = self._check_revision(
                    current,
                    document_id,
                    revision,
                    operation="index",
                    fingerprint=fingerprint,
                    payload_hash=payload_hash,
                    chunk_ids=current.chunk_ids,
                )

                if not identical:
                    raise RegistryStateError(
                        "Cannot finalize an unaccepted revision."
                    )

                if current.status is DocumentStatus.INDEXED:
                    return current

                if current.status is not DocumentStatus.PENDING_INDEX:
                    raise RegistryStateError(
                        "Expected a pending index operation."
                    )

                timestamp = datetime.now(
                    timezone.utc
                ).isoformat(timespec="microseconds")

                cursor = connection.execute(
                    """
                    UPDATE document_registry
                    SET status = ?,
                        updated_at = ?
                    WHERE document_id = ?
                      AND revision = ?
                      AND status = ?
                      AND fingerprint = ?
                      AND payload_hash = ?
                    """,
                    (
                        DocumentStatus.INDEXED.value,
                        timestamp,
                        document_id,
                        revision,
                        DocumentStatus.PENDING_INDEX.value,
                        fingerprint,
                        payload_hash,
                    ),
                )

                if cursor.rowcount != 1:
                    raise RegistryStateError(
                        "Index finalization did not update one record."
                    )

                record = self._get_record(
                    connection,
                    document_id,
                )

                if (
                    record is None
                    or record.document_id != current.document_id
                    or record.revision != current.revision
                    or record.fingerprint != current.fingerprint
                    or record.payload_hash != current.payload_hash
                    or record.chunk_ids != current.chunk_ids
                    or record.created_at != current.created_at
                    or record.updated_at != timestamp
                    or record.status is not DocumentStatus.INDEXED
                ):
                    raise RegistryStateError(
                        "The finalized operation is inconsistent."
                    )

                return record

    def reopen_index(
        self,
        document_id: str,
        revision: int,
        fingerprint: str,
        payload_hash: str,
    ) -> RegistryRecord:
        """Reopen an accepted index operation for repair.

        The caller must serialize the complete repair
        operation, including Qdrant verification,
        reopening, vector mutations and finalization.

        Repeated reopening of an already pending
        operation does not perform another update.
        """

        self._validate_document_id(document_id)

        self._validate_revision(revision)

        fingerprint = self._normalize_digest(
            fingerprint,
            "fingerprint",
        )

        payload_hash = self._normalize_digest(
            payload_hash,
            "payload_hash",
        )

        with self._open_existing() as connection:

            with self._transaction(connection):

                current = self._get_record(
                    connection,
                    document_id,
                )

                if current is None:
                    raise RegistryStateError(
                        "No accepted index operation exists."
                    )

                identical = self._check_revision(
                    current,
                    document_id,
                    revision,
                    operation="index",
                    fingerprint=fingerprint,
                    payload_hash=payload_hash,
                    chunk_ids=current.chunk_ids,
                )

                if not identical:
                    raise RegistryStateError(
                        "Cannot reopen an unaccepted revision."
                    )

                if current.status is DocumentStatus.PENDING_INDEX:
                    return current

                if current.status is not DocumentStatus.INDEXED:
                    raise RegistryStateError(
                        "Expected an indexed operation."
                    )

                timestamp = datetime.now(
                    timezone.utc
                ).isoformat(timespec="microseconds")

                cursor = connection.execute(
                    """
                    UPDATE document_registry
                    SET status = ?,
                        updated_at = ?
                    WHERE document_id = ?
                      AND revision = ?
                      AND status = ?
                      AND fingerprint = ?
                      AND payload_hash = ?
                    """,
                    (
                        DocumentStatus.PENDING_INDEX.value,
                        timestamp,
                        document_id,
                        revision,
                        DocumentStatus.INDEXED.value,
                        fingerprint,
                        payload_hash,
                    ),
                )

                if cursor.rowcount != 1:
                    raise RegistryStateError(
                        "Index reopening did not update one record."
                    )

                record = self._get_record(
                    connection,
                    document_id,
                )

                if (
                    record is None
                    or record.document_id != current.document_id
                    or record.revision != current.revision
                    or record.fingerprint != current.fingerprint
                    or record.payload_hash != current.payload_hash
                    or record.chunk_ids != current.chunk_ids
                    or record.created_at != current.created_at
                    or record.updated_at != timestamp
                    or record.status is not DocumentStatus.PENDING_INDEX
                ):
                    raise RegistryStateError(
                        "The reopened operation is inconsistent."
                    )

                return record

    def finalize_delete(
        self,
        document_id: str,
        revision: int,
    ) -> RegistryRecord:
        """Finalize an already accepted deletion operation.

        The caller must serialize the complete deletion
        operation and verify that no Qdrant points remain
        before calling this method.

        Identical completed operations are returned
        without performing another database update.
        """

        self._validate_delete_input(
            document_id,
            revision,
        )

        with self._open_existing() as connection:

            with self._transaction(connection):

                current = self._get_record(
                    connection,
                    document_id,
                )

                if current is None:
                    raise RegistryStateError(
                        "No accepted deletion operation exists."
                    )

                identical = self._check_revision(
                    current,
                    document_id,
                    revision,
                    operation="delete",
                )

                if not identical:
                    raise RegistryStateError(
                        "Cannot finalize an unaccepted revision."
                    )

                if current.status is DocumentStatus.DELETED:
                    return current

                if current.status is not DocumentStatus.PENDING_DELETE:
                    raise RegistryStateError(
                        "Expected a pending deletion operation."
                    )

                timestamp = datetime.now(
                    timezone.utc
                ).isoformat(timespec="microseconds")

                cursor = connection.execute(
                    """
                    UPDATE document_registry
                    SET status = ?,
                        updated_at = ?
                    WHERE document_id = ?
                      AND revision = ?
                      AND status = ?
                      AND fingerprint IS NULL
                      AND payload_hash IS NULL
                      AND chunk_count = 0
                    """,
                    (
                        DocumentStatus.DELETED.value,
                        timestamp,
                        document_id,
                        revision,
                        DocumentStatus.PENDING_DELETE.value,
                    ),
                )

                if cursor.rowcount != 1:
                    raise RegistryStateError(
                        "Deletion finalization did not update one record."
                    )

                record = self._get_record(
                    connection,
                    document_id,
                )

                if (
                    record is None
                    or record.document_id != current.document_id
                    or record.revision != current.revision
                    or record.fingerprint is not None
                    or record.payload_hash is not None
                    or record.chunk_ids != ()
                    or record.chunk_count != 0
                    or record.created_at != current.created_at
                    or record.updated_at != timestamp
                    or record.status is not DocumentStatus.DELETED
                ):
                    raise RegistryStateError(
                        "The finalized deletion is inconsistent."
                    )

                return record

    def reopen_delete(
        self,
        document_id: str,
        revision: int,
    ) -> RegistryRecord:
        """Reopen an accepted deletion operation for repair.

        The caller must serialize the complete repair,
        including Qdrant verification, reopening, vector
        deletion and finalization.

        Repeated reopening of an already pending deletion
        does not perform another database update.
        """

        self._validate_delete_input(
            document_id,
            revision,
        )

        with self._open_existing() as connection:

            with self._transaction(connection):

                current = self._get_record(
                    connection,
                    document_id,
                )

                if current is None:
                    raise RegistryStateError(
                        "No accepted deletion operation exists."
                    )

                identical = self._check_revision(
                    current,
                    document_id,
                    revision,
                    operation="delete",
                )

                if not identical:
                    raise RegistryStateError(
                        "Cannot reopen an unaccepted revision."
                    )

                if current.status is DocumentStatus.PENDING_DELETE:
                    return current

                if current.status is not DocumentStatus.DELETED:
                    raise RegistryStateError(
                        "Expected a finalized deletion operation."
                    )

                timestamp = datetime.now(
                    timezone.utc
                ).isoformat(timespec="microseconds")

                cursor = connection.execute(
                    """
                    UPDATE document_registry
                    SET status = ?,
                        updated_at = ?
                    WHERE document_id = ?
                      AND revision = ?
                      AND status = ?
                      AND fingerprint IS NULL
                      AND payload_hash IS NULL
                      AND chunk_count = 0
                    """,
                    (
                        DocumentStatus.PENDING_DELETE.value,
                        timestamp,
                        document_id,
                        revision,
                        DocumentStatus.DELETED.value,
                    ),
                )

                if cursor.rowcount != 1:
                    raise RegistryStateError(
                        "Deletion reopening did not update one record."
                    )

                record = self._get_record(
                    connection,
                    document_id,
                )

                if (
                    record is None
                    or record.document_id != current.document_id
                    or record.revision != current.revision
                    or record.fingerprint is not None
                    or record.payload_hash is not None
                    or record.chunk_ids != ()
                    or record.chunk_count != 0
                    or record.created_at != current.created_at
                    or record.updated_at != timestamp
                    or record.status is not DocumentStatus.PENDING_DELETE
                ):
                    raise RegistryStateError(
                        "The reopened deletion is inconsistent."
                    )

                return record
