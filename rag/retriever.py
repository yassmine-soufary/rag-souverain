
import math

from qdrant_client import QdrantClient, models

from ingestion.embeddings import generate_embeddings
from rag.query_processor import normalize_query

from rag.config import (
    QDRANT_URL,
    COLLECTION_NAME,
    QDRANT_TIMEOUT,
    VECTOR_SIZE,
    DEFAULT_TOP_K,
    MAX_TOP_K
)


client = QdrantClient(
    url=QDRANT_URL,
    timeout=QDRANT_TIMEOUT
)


def retrieve_chunks(
    question,
    document_ids,
    top_k=DEFAULT_TOP_K,
    score_threshold=None
):
    """
    Search for relevant chunks in authorized documents.

    Args:
        question: User question.
        document_ids: List of authorized document IDs.
        top_k: Maximum number of results.
        score_threshold: Optional minimum similarity score.

    Returns:
        Relevant chunks with scores and metadata.

    Raises:
        ValueError: Invalid input parameters.
        RuntimeError: Invalid embeddings or unauthorized results.
    """

    # Validate question
    if not isinstance(question, str) or not question.strip():
        raise ValueError("Question must not be empty")

    question = question.strip()

    # Validate authorized document IDs
    if not isinstance(document_ids, list):
        raise ValueError("document_ids must be a list")

    if any(
        not isinstance(doc_id, str)
        or not doc_id.strip()
        for doc_id in document_ids
    ):
        raise ValueError(
            "document_ids must contain non-empty strings"
        )

    # Validate top_k
    if (
        isinstance(top_k, bool)
        or not isinstance(top_k, int)
        or not 1 <= top_k <= MAX_TOP_K
    ):
        raise ValueError(
            f"top_k must be between 1 and {MAX_TOP_K}"
        )

    # Validate optional cosine similarity threshold
    if score_threshold is not None:

        if (
            isinstance(score_threshold, bool)
            or not isinstance(score_threshold, (int, float))
            or not math.isfinite(score_threshold)
            or not -1 <= score_threshold <= 1
        ):
            raise ValueError(
                "score_threshold must be between -1 and 1"
            )

    # Security: never search all documents
    if not document_ids:
        return []

    # Remove duplicate authorized IDs
    document_ids = list(dict.fromkeys(document_ids))

    authorized_ids = set(document_ids)

    # Normalize technical terminology
    normalized_question = normalize_query(question)

    # Generate query embedding
    embeddings = generate_embeddings(
        [normalized_question],
        is_query=True
    )

    # Validate embedding count
    if len(embeddings) != 1:
        raise RuntimeError(
            "Expected exactly one query embedding"
        )

    query_vector = embeddings[0]

    # Validate embedding dimension
    if len(query_vector) != VECTOR_SIZE:
        raise RuntimeError(
            f"Expected vector size {VECTOR_SIZE}, "
            f"received {len(query_vector)}"
        )

    # Validate embedding values
    if not all(math.isfinite(value) for value in query_vector):
        raise RuntimeError(
            "Query embedding contains invalid values"
        )

    # Restrict search to authorized documents
    document_filter = models.Filter(
        must=[
            models.FieldCondition(
                key="document_id",
                match=models.MatchAny(
                    any=document_ids
                )
            )
        ]
    )

    # Semantic search
    response = client.query_points(
        collection_name=COLLECTION_NAME,
        query=query_vector,
        query_filter=document_filter,
        limit=top_k,
        score_threshold=score_threshold,
        with_payload=True,
        with_vectors=False
    )

    results = []

    for point in response.points:

        payload = point.payload or {}

        document_id = payload.get("document_id")

        # Additional security check
        if document_id not in authorized_ids:
            raise RuntimeError(
                "Qdrant returned an unauthorized document"
            )

        results.append({
            "chunk_id": str(point.id),
            "text": payload.get("text", ""),
            "score": float(point.score),
            "document_id": document_id,
            "filename": payload.get("filename"),
            "page": payload.get("page"),
            "pages": payload.get("pages") or [],
            "page_start": payload.get("page_start"),
            "page_end": payload.get("page_end"),
            "section": payload.get("section"),
            "owner_id": payload.get("owner_id"),
            "collection": payload.get("collection")
        })

    return results
