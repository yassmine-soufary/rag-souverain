import sqlite3
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest

from rag.registry import (
    DocumentRegistry,
    DocumentStatus,
    RegistryNotInitializedError,
    RegistryStateError,
    StaleRevisionError,
    RevisionConflictError,
    compute_payload_hash,
)


F = "a" * 64
H = "b" * 64


@pytest.fixture
def registry(tmp_path):
    instance = DocumentRegistry(
        tmp_path / "revisions.sqlite3"
    )
    instance.initialize()
    return instance


def index_document(registry, document_id, revision=1):
    registry.begin_index(
        document_id,
        revision,
        F,
        H,
        [str(uuid4())],
    )
    return registry.finalize_index(
        document_id,
        revision,
        F,
        H,
    )


def test_uninitialized_registry(tmp_path):
    db = tmp_path / "missing.sqlite3"
    registry = DocumentRegistry(db)

    with pytest.raises(RegistryNotInitializedError):
        registry.get_document("doc")

    assert not db.exists()


def test_initialization_is_idempotent(registry):
    record = index_document(registry, "doc")
    registry.initialize()
    assert registry.get_document("doc") == record


def test_index_lifecycle(registry):
    pending = registry.begin_index(
        "doc", 1, F, H, [str(uuid4())]
    )

    assert pending.status is DocumentStatus.PENDING_INDEX
    assert registry.get_searchable_documents(["doc"]) == []

    indexed = registry.finalize_index("doc", 1, F, H)

    assert indexed.status is DocumentStatus.INDEXED
    assert registry.get_searchable_documents(["doc"]) == [
        indexed
    ]


def test_index_idempotence(registry):
    ids = [str(uuid4())]

    pending = registry.begin_index("doc", 1, F, H, ids)

    assert registry.begin_index(
        "doc", 1, F, H, ids
    ) == pending

    indexed = registry.finalize_index("doc", 1, F, H)

    assert registry.finalize_index(
        "doc", 1, F, H
    ) == indexed

    assert registry.begin_index(
        "doc", 1, F, H, ids
    ) == indexed


def test_revision_conflicts(registry):
    indexed = index_document(registry, "doc", 3)

    with pytest.raises(StaleRevisionError):
        registry.begin_delete("doc", 2)

    with pytest.raises(RevisionConflictError):
        registry.begin_delete("doc", 3)

    with pytest.raises(RevisionConflictError):
        registry.begin_index(
            "doc", 3, "c" * 64, H, [str(uuid4())]
        )

    assert registry.get_document("doc") == indexed


def test_index_repair(registry):
    indexed = index_document(registry, "doc")

    pending = registry.reopen_index("doc", 1, F, H)

    assert pending.status is DocumentStatus.PENDING_INDEX
    assert pending.chunk_ids == indexed.chunk_ids
    assert registry.get_searchable_documents(["doc"]) == []

    assert registry.reopen_index(
        "doc", 1, F, H
    ) == pending

    repaired = registry.finalize_index("doc", 1, F, H)

    assert repaired.is_searchable
    assert repaired.revision == 1


def test_delete_lifecycle(registry):
    index_document(registry, "doc")

    pending = registry.begin_delete("doc", 2)

    assert pending.status is DocumentStatus.PENDING_DELETE
    assert not pending.is_searchable

    deleted = registry.finalize_delete("doc", 2)

    assert deleted.status is DocumentStatus.DELETED
    assert deleted.fingerprint is None
    assert deleted.payload_hash is None
    assert deleted.chunk_ids == ()
    assert deleted.chunk_count == 0

    assert registry.finalize_delete("doc", 2) == deleted
    assert registry.begin_delete("doc", 2) == deleted


def test_unknown_document_tombstone(registry):
    registry.begin_delete("unknown", 5)
    deleted = registry.finalize_delete("unknown", 5)

    assert deleted.status is DocumentStatus.DELETED

    with pytest.raises(StaleRevisionError):
        registry.begin_index(
            "unknown", 4, F, H, [str(uuid4())]
        )

    assert registry.get_document("unknown") == deleted


def test_delete_repair(registry):
    registry.begin_delete("doc", 2)
    deleted = registry.finalize_delete("doc", 2)

    pending = registry.reopen_delete("doc", 2)

    assert pending.status is DocumentStatus.PENDING_DELETE
    assert pending.revision == deleted.revision
    assert pending.created_at == deleted.created_at
    assert not pending.is_searchable

    assert registry.reopen_delete("doc", 2) == pending

    repaired = registry.finalize_delete("doc", 2)

    assert repaired.status is DocumentStatus.DELETED
    assert not repaired.is_searchable


def test_new_revision_after_deletion(registry):
    registry.begin_delete("doc", 2)
    registry.finalize_delete("doc", 2)

    with pytest.raises(RevisionConflictError):
        registry.begin_index(
            "doc", 2, F, H, [str(uuid4())]
        )

    indexed = index_document(registry, "doc", 3)

    with pytest.raises(StaleRevisionError):
        registry.finalize_delete("doc", 2)

    assert registry.get_document("doc") == indexed


def test_document_isolation(registry):
    index_document(registry, "doc-A")
    second = index_document(registry, "doc-B")

    registry.begin_delete("doc-A", 2)

    assert registry.get_searchable_documents(
        ["doc-A", "doc-B", "unknown", "doc-B"]
    ) == [second]


def test_persistence_and_pending_recovery(tmp_path):
    db = tmp_path / "revisions.sqlite3"

    first = DocumentRegistry(db)
    first.initialize()

    indexed = index_document(first, "indexed")

    pending_index = first.begin_index(
        "pending-index", 2, F, H, [str(uuid4())]
    )

    pending_delete = first.begin_delete(
        "pending-delete", 3
    )

    first.begin_delete("deleted", 4)
    deleted = first.finalize_delete("deleted", 4)

    second = DocumentRegistry(db)
    second.initialize()

    assert second.get_document("indexed") == indexed
    assert second.get_document("pending-index") == pending_index
    assert second.get_document("pending-delete") == pending_delete
    assert second.get_document("deleted") == deleted

    assert second.get_searchable_documents(
        ["indexed", "pending-index", "pending-delete", "deleted"]
    ) == [indexed]

    assert second.finalize_index(
        "pending-index", 2, F, H
    ).is_searchable

    assert second.finalize_delete(
        "pending-delete", 3
    ).status is DocumentStatus.DELETED

    connection = sqlite3.connect(db)
    try:
        assert connection.execute(
            "PRAGMA integrity_check"
        ).fetchone() == ("ok",)

        assert connection.execute(
            "PRAGMA journal_mode"
        ).fetchone() == ("wal",)
    finally:
        connection.close()


def test_transaction_rollback(tmp_path):
    class FaultRegistry(DocumentRegistry):
        inject_failure = False

        def _get_record(self, connection, document_id):
            record = super()._get_record(
                connection, document_id
            )

            if (
                self.inject_failure
                and record is not None
                and record.status is DocumentStatus.INDEXED
            ):
                assert connection.in_transaction
                raise RegistryStateError("Injected failure")

            return record

    db = tmp_path / "rollback.sqlite3"
    registry = FaultRegistry(db)
    registry.initialize()

    pending = registry.begin_index(
        "doc", 1, F, H, [str(uuid4())]
    )

    registry.inject_failure = True

    with pytest.raises(RegistryStateError):
        registry.finalize_index("doc", 1, F, H)

    fresh = DocumentRegistry(db)

    assert fresh.get_document("doc") == pending
    assert fresh.get_searchable_documents(["doc"]) == []

    assert fresh.finalize_index(
        "doc", 1, F, H
    ).is_searchable


def test_concurrent_revisions(tmp_path):
    db = tmp_path / "concurrent.sqlite3"

    registry = DocumentRegistry(db)
    registry.initialize()

    barrier = Barrier(2)

    def submit(revision):
        local = DocumentRegistry(db)
        barrier.wait(timeout=10)

        try:
            local.begin_index(
                "doc", revision, F, H, [str(uuid4())]
            )
            return "accepted"
        except StaleRevisionError:
            return "stale"

    with ThreadPoolExecutor(max_workers=2) as executor:
        old = executor.submit(submit, 1)
        new = executor.submit(submit, 2)

        assert old.result(timeout=30) in (
            "accepted", "stale"
        )
        assert new.result(timeout=30) == "accepted"

    record = registry.get_document("doc")

    assert record.revision == 2
    assert record.status is DocumentStatus.PENDING_INDEX
    assert len(registry.list_documents()) == 1


def test_payload_hash():
    first = [{"text": "Bonjour", "page": 1}]
    reordered = [{"page": 1, "text": "Bonjour"}]
    changed = [{"text": "Bonsoir", "page": 1}]

    assert compute_payload_hash(first) == compute_payload_hash(
        reordered
    )

    assert compute_payload_hash(first) != compute_payload_hash(
        changed
    )

    assert len(compute_payload_hash(first)) == 64

    with pytest.raises(ValueError):
        compute_payload_hash([])
