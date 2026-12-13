
"""Unit tests for the internal RAG API schemas."""

from copy import deepcopy

import pytest

from pydantic import ValidationError

from rag.schemas import (
    ChunkPayload,
    DocumentIndexRequest,
    DocumentIndexResponse,
    DocumentDeleteResponse,
    DocumentInventoryItem,
    DocumentInventoryResponse,
    RAGQueryRequest,
    RAGSource,
    RAGQueryResponse,
    HealthResponse,
    GenerationHealthResponse,
    ErrorResponse
)


# ==================================================
# Test fixtures
# ==================================================

@pytest.fixture
def valid_chunk():

    return {
        "chunk_id": "11111111-1111-4111-8111-111111111111",
        "chunk_index": 0,
        "document_id": "document-1",
        "filename": "kubernetes.pdf",
        "source": "minio",
        "storage_key": "document-1",
        "owner_id": "user1",
        "collection": "private-user1",
        "date": "2026-12-13",
        "text": "Kubernetes orchestrates containers.",
        "section": "Introduction",
        "page": 1,
        "pages": [1],
        "page_start": 1,
        "page_end": 1,
        "char_count": 34,
        "token_count": 8,
        "merged_from": ["segment-1"]
    }


@pytest.fixture
def valid_index_request(valid_chunk):

    return {
        "revision": 1,
        "fingerprint": "a" * 64,
        "chunks": [valid_chunk]
    }


@pytest.fixture
def valid_inventory_item():

    return {
        "document_id": "document-1",
        "revision": 1,
        "fingerprint": "a" * 64,
        "status": "indexed",
        "chunk_count": 1,
        "chunk_ids": [
            "11111111-1111-4111-8111-111111111111"
        ]
    }


@pytest.fixture
def valid_source(valid_chunk):

    return {
        "document_id": valid_chunk["document_id"],
        "filename": valid_chunk["filename"],
        "chunk_id": valid_chunk["chunk_id"],
        "page": valid_chunk["page"],
        "pages": valid_chunk["pages"],
        "page_start": valid_chunk["page_start"],
        "page_end": valid_chunk["page_end"],
        "score": 0.85
    }


# ==================================================
# Chunk validation
# ==================================================

def test_valid_chunk(valid_chunk):

    result = ChunkPayload.model_validate(
        valid_chunk
    )

    assert result.model_dump(
        mode="json"
    ) == valid_chunk


def test_chunk_without_pagination(valid_chunk):

    valid_chunk.update({
        "page": None,
        "pages": [],
        "page_start": None,
        "page_end": None,
        "section": None
    })

    result = ChunkPayload.model_validate(
        valid_chunk
    )

    assert result.page is None
    assert result.pages == []
    assert result.section is None


def test_multi_page_chunk(valid_chunk):

    valid_chunk.update({
        "page": 24,
        "pages": [24, 25],
        "page_start": 24,
        "page_end": 25
    })

    result = ChunkPayload.model_validate(
        valid_chunk
    )

    assert result.pages == [24, 25]


@pytest.mark.parametrize(
    "field, value",
    [
        ("chunk_id", "invalid-uuid"),
        ("chunk_id", ""),
        (
            "chunk_id",
            "AAAAAAAA-AAAA-4AAA-8AAA-AAAAAAAAAAAA"
        ),
        ("chunk_index", -1),
        ("chunk_index", True),
        ("chunk_index", "0"),
        ("document_id", ""),
        ("document_id", "   "),
        ("filename", ""),
        ("owner_id", ""),
        ("collection", ""),
        ("storage_key", ""),
        ("text", ""),
        ("text", "   "),
        ("text", 123),
        ("char_count", -1),
        ("token_count", -1),
        ("token_count", True),
        ("merged_from", [123])
    ]
)
def test_invalid_chunk_fields(
    valid_chunk,
    field,
    value
):

    valid_chunk[field] = value

    with pytest.raises(ValidationError):

        ChunkPayload.model_validate(
            valid_chunk
        )


def test_unknown_chunk_field(valid_chunk):

    valid_chunk["unexpected_field"] = "value"

    with pytest.raises(ValidationError):

        ChunkPayload.model_validate(
            valid_chunk
        )


def test_missing_chunk_text(valid_chunk):

    del valid_chunk["text"]

    with pytest.raises(ValidationError):

        ChunkPayload.model_validate(
            valid_chunk
        )


# ==================================================
# Page metadata
# ==================================================

@pytest.mark.parametrize(
    "changes",
    [
        {"page": 0},
        {"page": True},
        {"page": "1"},
        {"pages": [1, 1]},
        {"pages": [2, 1]},
        {"pages": [0]},
        {"pages": [True]},
        {"page": 2},
        {"page_start": 2},
        {"page_end": 3},
        {"pages": []}
    ]
)
def test_invalid_page_metadata(
    valid_chunk,
    changes
):

    valid_chunk.update(changes)

    with pytest.raises(ValidationError):

        ChunkPayload.model_validate(
            valid_chunk
        )


# ==================================================
# Document indexing
# ==================================================

def test_valid_index_request(
    valid_index_request
):

    result = DocumentIndexRequest.model_validate(
        valid_index_request
    )

    assert result.revision == 1
    assert len(result.chunks) == 1


def test_fingerprint_normalization(
    valid_index_request
):

    valid_index_request["fingerprint"] = "A" * 64

    result = DocumentIndexRequest.model_validate(
        valid_index_request
    )

    assert result.fingerprint == "a" * 64


@pytest.mark.parametrize(
    "revision",
    [0, -1, True, "1", 1.5]
)
def test_invalid_revision(
    valid_index_request,
    revision
):

    valid_index_request["revision"] = revision

    with pytest.raises(ValidationError):

        DocumentIndexRequest.model_validate(
            valid_index_request
        )


@pytest.mark.parametrize(
    "fingerprint",
    [
        "",
        "a" * 63,
        "a" * 65,
        "z" * 64,
        123
    ]
)
def test_invalid_fingerprint(
    valid_index_request,
    fingerprint
):

    valid_index_request["fingerprint"] = fingerprint

    with pytest.raises(ValidationError):

        DocumentIndexRequest.model_validate(
            valid_index_request
        )


def test_empty_index_request(
    valid_index_request
):

    valid_index_request["chunks"] = []

    with pytest.raises(ValidationError):

        DocumentIndexRequest.model_validate(
            valid_index_request
        )


def test_duplicate_chunk_ids(
    valid_index_request
):

    duplicate = deepcopy(
        valid_index_request["chunks"][0]
    )

    valid_index_request["chunks"].append(
        duplicate
    )

    with pytest.raises(ValidationError):

        DocumentIndexRequest.model_validate(
            valid_index_request
        )


@pytest.mark.parametrize(
    "field, value",
    [
        ("document_id", "document-2"),
        ("owner_id", "user2"),
        ("collection", "private-user2"),
        ("storage_key", "different-key"),
        ("filename", "different.pdf")
    ]
)
def test_inconsistent_document_metadata(
    valid_index_request,
    field,
    value
):

    second = deepcopy(
        valid_index_request["chunks"][0]
    )

    second["chunk_id"] = (
        "22222222-2222-4222-8222-222222222222"
    )

    second["chunk_index"] = 1
    second[field] = value

    valid_index_request["chunks"].append(
        second
    )

    with pytest.raises(ValidationError):

        DocumentIndexRequest.model_validate(
            valid_index_request
        )


# ==================================================
# Query validation
# ==================================================

def test_query_defaults():

    result = RAGQueryRequest(
        question="What is Kubernetes?",
        document_ids=["document-1"]
    )

    assert result.top_k == 5
    assert result.score_threshold is None


def test_query_question_normalization():

    result = RAGQueryRequest(
        question="  What is Docker?  ",
        document_ids=["document-1"]
    )

    assert result.question == "What is Docker?"


def test_empty_authorized_scope():

    result = RAGQueryRequest(
        question="What is Kubernetes?",
        document_ids=[]
    )

    assert result.document_ids == []


def test_missing_authorized_scope():

    with pytest.raises(ValidationError):

        RAGQueryRequest(
            question="What is Kubernetes?"
        )


@pytest.mark.parametrize(
    "question",
    ["", "   ", "\n\t", 123, None]
)
def test_invalid_question(question):

    with pytest.raises(ValidationError):

        RAGQueryRequest(
            question=question,
            document_ids=[]
        )


@pytest.mark.parametrize(
    "document_ids",
    [
        None,
        "document-1",
        [""],
        ["   "],
        [123],
        [True]
    ]
)
def test_invalid_document_ids(document_ids):

    with pytest.raises(ValidationError):

        RAGQueryRequest(
            question="Test question",
            document_ids=document_ids
        )


@pytest.mark.parametrize(
    "top_k",
    [1, 5, 50]
)
def test_valid_top_k(top_k):

    result = RAGQueryRequest(
        question="Test question",
        document_ids=[],
        top_k=top_k
    )

    assert result.top_k == top_k


@pytest.mark.parametrize(
    "top_k",
    [0, -1, 51, True, "5", 1.5]
)
def test_invalid_top_k(top_k):

    with pytest.raises(ValidationError):

        RAGQueryRequest(
            question="Test question",
            document_ids=[],
            top_k=top_k
        )


@pytest.mark.parametrize(
    "threshold",
    [None, -1, 0, 0.8, 1]
)
def test_valid_threshold(threshold):

    result = RAGQueryRequest(
        question="Test question",
        document_ids=[],
        score_threshold=threshold
    )

    assert result.score_threshold == threshold


@pytest.mark.parametrize(
    "threshold",
    [
        -1.01,
        1.01,
        True,
        "0.8",
        float("nan"),
        float("inf"),
        float("-inf")
    ]
)
def test_invalid_threshold(threshold):

    with pytest.raises(ValidationError):

        RAGQueryRequest(
            question="Test question",
            document_ids=[],
            score_threshold=threshold
        )


def test_query_unknown_field():

    with pytest.raises(ValidationError):

        RAGQueryRequest(
            question="Test question",
            document_ids=[],
            owner_id="user2"
        )


# ==================================================
# Inventory and recovery
# ==================================================

def test_valid_inventory(
    valid_inventory_item
):

    result = DocumentInventoryItem.model_validate(
        valid_inventory_item
    )

    assert result.status == "indexed"
    assert result.chunk_count == 1


def test_inventory_missing_points(
    valid_inventory_item
):

    valid_inventory_item.update({
        "chunk_count": 0,
        "chunk_ids": []
    })

    result = DocumentInventoryItem.model_validate(
        valid_inventory_item
    )

    assert result.status == "indexed"
    assert result.chunk_count == 0


def test_pending_inventory(
    valid_inventory_item
):

    valid_inventory_item["status"] = "pending"

    result = DocumentInventoryItem.model_validate(
        valid_inventory_item
    )

    assert result.status == "pending"


def test_deleted_tombstone(
    valid_inventory_item
):

    valid_inventory_item.update({
        "revision": 2,
        "fingerprint": None,
        "status": "deleted",
        "chunk_count": 0,
        "chunk_ids": []
    })

    result = DocumentInventoryItem.model_validate(
        valid_inventory_item
    )

    assert result.status == "deleted"
    assert result.fingerprint is None
    assert result.chunk_count == 0


def test_deleted_document_with_residual_points(
    valid_inventory_item
):

    valid_inventory_item.update({
        "revision": 2,
        "fingerprint": None,
        "status": "deleted"
    })

    result = DocumentInventoryItem.model_validate(
        valid_inventory_item
    )

    assert result.status == "deleted"
    assert result.chunk_count == 1


@pytest.mark.parametrize(
    "changes",
    [
        {"status": "unknown"},
        {"revision": 0},
        {"chunk_count": -1},
        {"chunk_count": 2},
        {"fingerprint": None},
        {"status": "deleted"},
        {
            "chunk_count": 2,
            "chunk_ids": ["same-id", "same-id"]
        }
    ]
)
def test_invalid_inventory(
    valid_inventory_item,
    changes
):

    valid_inventory_item.update(changes)

    with pytest.raises(ValidationError):

        DocumentInventoryItem.model_validate(
            valid_inventory_item
        )


def test_empty_inventory():

    result = DocumentInventoryResponse(
        documents=[]
    )

    assert result.documents == []


def test_duplicate_inventory_documents(
    valid_inventory_item
):

    with pytest.raises(ValidationError):

        DocumentInventoryResponse(
            documents=[
                valid_inventory_item,
                deepcopy(valid_inventory_item)
            ]
        )


# ==================================================
# API responses
# ==================================================

def test_index_response():

    result = DocumentIndexResponse(
        document_id="document-1",
        revision=1,
        chunk_count=2
    )

    assert result.model_dump() == {
        "document_id": "document-1",
        "revision": 1,
        "status": "indexed",
        "chunk_count": 2
    }


def test_invalid_index_response():

    with pytest.raises(ValidationError):

        DocumentIndexResponse(
            document_id="document-1",
            revision=1,
            chunk_count=0
        )


def test_delete_response():

    result = DocumentDeleteResponse(
        document_id="document-1",
        revision=2
    )

    assert result.model_dump() == {
        "document_id": "document-1",
        "revision": 2,
        "status": "deleted"
    }


def test_invalid_delete_response():

    with pytest.raises(ValidationError):

        DocumentDeleteResponse(
            document_id="document-1",
            revision=2,
            status="indexed"
        )


def test_valid_source(valid_source):

    result = RAGSource.model_validate(
        valid_source
    )

    assert result.score == 0.85


@pytest.mark.parametrize(
    "score",
    [
        -1.1,
        1.1,
        True,
        "0.8",
        float("nan"),
        float("inf")
    ]
)
def test_invalid_source_score(
    valid_source,
    score
):

    valid_source["score"] = score

    with pytest.raises(ValidationError):

        RAGSource.model_validate(
            valid_source
        )


def test_query_response(valid_source):

    result = RAGQueryResponse(
        answer="Kubernetes orchestrates containers.",
        sources=[valid_source]
    )

    assert result.success is True
    assert len(result.sources) == 1


def test_abstention_response():

    result = RAGQueryResponse(
        answer="No relevant information found.",
        sources=[]
    )

    assert result.success is True
    assert result.sources == []


def test_invalid_query_response():

    with pytest.raises(ValidationError):

        RAGQueryResponse(
            answer="   ",
            sources=[]
        )


def test_health_response():

    result = HealthResponse()

    assert result.model_dump() == {
        "status": "ok"
    }


def test_generation_health_response():

    result = GenerationHealthResponse(
        model="qwen2.5:3b"
    )

    assert result.model_dump() == {
        "status": "ok",
        "model": "qwen2.5:3b"
    }


def test_invalid_health_status():

    with pytest.raises(ValidationError):

        HealthResponse(
            status="unknown"
        )


def test_structured_error_response():

    result = ErrorResponse(
        detail={
            "code": "STALE_REVISION",
            "message": "The revision is outdated.",
            "document_id": "document-1",
            "received_revision": 1,
            "current_revision": 2
        }
    )

    assert result.detail.code == "STALE_REVISION"
    assert result.detail.received_revision == 1
    assert result.detail.current_revision == 2


def test_invalid_error_response():

    with pytest.raises(ValidationError):

        ErrorResponse(
            detail={
                "code": "",
                "message": "Invalid request"
            }
        )
