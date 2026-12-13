"""Semantic retrieval with verified document scope."""

import math

from qdrant_client import QdrantClient, models

from rag.embeddings import generate_embeddings
from rag.query_processor import normalize_query

from rag.registry import compute_payload_hash

from rag.document_service import (
    DocumentConsistencyError,
    VectorStoreError,
)

from rag.config import (
    QDRANT_URL,
    COLLECTION_NAME,
    QDRANT_TIMEOUT,
    VECTOR_SIZE,
    DEFAULT_TOP_K,
    MAX_TOP_K,
)


client = QdrantClient(
    url=QDRANT_URL,
    timeout=QDRANT_TIMEOUT,
)


def retrieve_chunks(
    question,
    document_ids,
    top_k=DEFAULT_TOP_K,
    score_threshold=None,
    *,
    verified_scope=None,
):
    """Retrieve relevant chunks within an authorized scope."""

    # Validate question

    if not isinstance(question, str) or not question.strip():
        raise ValueError(
            "Question must not be empty"
        )

    question = question.strip()

    # Validate authorized document IDs

    if not isinstance(document_ids, list):
        raise ValueError(
            "document_ids must be a list"
        )

    if any(
        not isinstance(doc_id, str)
        or not doc_id.strip()
        or chr(0) in doc_id
        for doc_id in document_ids
    ):
        raise ValueError(
            "Invalid authorized document ID"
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

    # Validate similarity threshold

    if score_threshold is not None:

        if (
            isinstance(score_threshold, bool)
            or not isinstance(
                score_threshold,
                (int, float),
            )
            or not math.isfinite(score_threshold)
            or not -1 <= score_threshold <= 1
        ):
            raise ValueError(
                "score_threshold must be between -1 and 1"
            )

    document_ids = list(
        dict.fromkeys(document_ids)
    )

    authorized_ids = set(document_ids)

    # Validate verified search scope

    allowed_chunk_ids = set()

    if verified_scope is not None:

        if not isinstance(verified_scope, dict):
            raise ValueError(
                "Invalid verified search scope"
            )

        if set(verified_scope) != authorized_ids:
            raise DocumentConsistencyError(
                "Verified scope does not match authorized IDs."
            )

        for document_id, entry in verified_scope.items():

            chunk_ids = entry["chunk_ids"]

            payloads = entry["payloads"]

            if (
                not chunk_ids
                or len(set(chunk_ids)) != len(chunk_ids)
                or set(chunk_ids) != set(payloads)
            ):
                raise DocumentConsistencyError(
                    "Invalid verified chunk inventory."
                )

            for chunk_id in chunk_ids:

                payload = payloads[chunk_id]

                if (
                    not isinstance(payload, dict)
                    or payload.get("document_id") != document_id
                    or payload.get("chunk_id") != chunk_id
                ):
                    raise DocumentConsistencyError(
                        "Invalid verified chunk ownership."
                    )

                if chunk_id in allowed_chunk_ids:
                    raise DocumentConsistencyError(
                        "Duplicate verified chunk ownership."
                    )

                allowed_chunk_ids.add(chunk_id)

            try:

                actual_hash = compute_payload_hash(
                    [
                        payloads[chunk_id]
                        for chunk_id in chunk_ids
                    ]
                )

            except ValueError as exc:

                raise DocumentConsistencyError(
                    "Invalid verified payload."
                ) from exc

            if actual_hash != entry["payload_hash"]:

                raise DocumentConsistencyError(
                    "Verified payload hash mismatch."
                )

    # Never perform an unrestricted search

    if not document_ids:
        return []

    if (
        verified_scope is not None
        and not allowed_chunk_ids
    ):
        return []

    # Generate query embedding

    normalized_question = normalize_query(
        question
    )

    embeddings = generate_embeddings(
        [normalized_question],
        is_query=True,
    )

    if len(embeddings) != 1:
        raise RuntimeError(
            "Expected exactly one query embedding"
        )

    query_vector = embeddings[0]

    if len(query_vector) != VECTOR_SIZE:
        raise RuntimeError(
            "Invalid query embedding dimension"
        )

    if not all(
        math.isfinite(value)
        for value in query_vector
    ):
        raise RuntimeError(
            "Query embedding contains invalid values"
        )

    # Restrict Qdrant search

    conditions = [
        models.FieldCondition(
            key="document_id",
            match=models.MatchAny(
                any=document_ids
            ),
        )
    ]

    if verified_scope is not None:

        conditions.append(
            models.HasIdCondition(
                has_id=sorted(allowed_chunk_ids)
            )
        )

    document_filter = models.Filter(
        must=conditions
    )

    # Semantic search

    try:

        response = client.query_points(
            collection_name=COLLECTION_NAME,
            query=query_vector,
            query_filter=document_filter,
            limit=top_k,
            score_threshold=score_threshold,
            with_payload=True,
            with_vectors=False,
        )

    except Exception as exc:

        raise VectorStoreError(
            "Vector search failed."
        ) from exc

    results = []

    seen_ids = set()

    # Validate every returned point

    for point in response.points:

        payload = point.payload

        if not isinstance(payload, dict):
            raise DocumentConsistencyError(
                "Invalid retrieved payload."
            )

        document_id = payload.get(
            "document_id"
        )

        chunk_id = str(point.id)

        if (
            not isinstance(document_id, str)
            or document_id not in authorized_ids
        ):
            raise DocumentConsistencyError(
                "Qdrant returned an unauthorized document."
            )

        if chunk_id in seen_ids:
            raise DocumentConsistencyError(
                "Qdrant returned a duplicate chunk."
            )

        seen_ids.add(chunk_id)

        # Verify the point against the trusted snapshot

        if verified_scope is not None:

            entry = verified_scope[document_id]

            expected = entry["payloads"].get(
                chunk_id
            )

            if expected is None:

                raise DocumentConsistencyError(
                    "Qdrant returned an unauthorized chunk."
                )

            try:

                matches = (
                    compute_payload_hash([payload])
                    == compute_payload_hash([expected])
                )

            except ValueError as exc:

                raise DocumentConsistencyError(
                    "Invalid retrieved payload."
                ) from exc

            if not matches:

                raise DocumentConsistencyError(
                    "Retrieved payload differs from verified scope."
                )

            # Use only the verified payload

            payload = expected

        # Validate similarity score

        score = float(point.score)

        if (
            not math.isfinite(score)
            or not -1.000001 <= score <= 1.000001
        ):
            raise DocumentConsistencyError(
                "Invalid similarity score."
            )

        # Normalize minor floating-point deviations

        score = max(-1.0, min(1.0, score))

        results.append({
            "chunk_id": chunk_id,
            "text": payload.get("text", ""),
            "score": score,
            "document_id": document_id,
            "filename": payload.get("filename"),
            "page": payload.get("page"),
            "pages": payload.get("pages") or [],
            "page_start": payload.get("page_start"),
            "page_end": payload.get("page_end"),
            "section": payload.get("section"),
            "owner_id": payload.get("owner_id"),
            "collection": payload.get("collection"),
        })

    if len(results) > top_k:

        raise DocumentConsistencyError(
            "Qdrant returned too many results."
        )

    return results


def retrieve_verified_chunks(
    question,
    verified_scope,
    top_k=DEFAULT_TOP_K,
    score_threshold=None,
):
    """Search exclusively within a verified document snapshot."""

    if not isinstance(verified_scope, dict):
        raise ValueError(
            "Invalid verified search scope."
        )

    return retrieve_chunks(
        question=question,
        document_ids=list(verified_scope),
        top_k=top_k,
        score_threshold=score_threshold,
        verified_scope=verified_scope,
    )
