
import json
from pathlib import Path

from qdrant_client import QdrantClient, models

from rag.embeddings import generate_embeddings

from rag.config import (
    QDRANT_URL,
    COLLECTION_NAME,
    QDRANT_TIMEOUT,
    VECTOR_SIZE,
    BATCH_SIZE
)


client = QdrantClient(
    url=QDRANT_URL,
    timeout=QDRANT_TIMEOUT
)


import logging

logger = logging.getLogger(__name__)


def create_collection():
    """Create and validate the Qdrant collection."""

    if client.collection_exists(COLLECTION_NAME):

        info = client.get_collection(COLLECTION_NAME)
        vectors_config = info.config.params.vectors

        if (
            not isinstance(vectors_config, models.VectorParams)
            or vectors_config.size != VECTOR_SIZE
            or vectors_config.distance != models.Distance.COSINE
        ):
            raise ValueError(
                "Incompatible Qdrant collection configuration"
            )

        logger.info("Vector collection already exists")
        return

    client.create_collection(
        collection_name=COLLECTION_NAME,
        vectors_config=models.VectorParams(
            size=VECTOR_SIZE,
            distance=models.Distance.COSINE
        )
    )

    logger.info("Vector collection created")


def get_existing_points(document_id):
    """Retrieve all existing point IDs for one document."""

    existing_ids = set()
    offset = None

    while True:

        points, next_offset = client.scroll(
            collection_name=COLLECTION_NAME,
            scroll_filter=models.Filter(
                must=[
                    models.FieldCondition(
                        key="document_id",
                        match=models.MatchValue(
                            value=document_id
                        )
                    )
                ]
            ),
            limit=256,
            offset=offset,
            with_payload=False,
            with_vectors=False
        )

        existing_ids.update(
            str(point.id) for point in points
        )

        if next_offset is None:
            break

        offset = next_offset

    return existing_ids


def index_document(chunks):
    """
    Synchronize one document with Qdrant.

    Insert new chunks, update existing chunks,
    and delete obsolete chunks.
    """

    if not chunks:
        raise ValueError("chunks must not be empty")

    for chunk in chunks:

        if not chunk.get("document_id"):
            raise ValueError("Missing document_id")

        if not chunk.get("chunk_id"):
            raise ValueError("Missing chunk_id")

        text = chunk.get("text")

        if not isinstance(text, str) or not text.strip():
            raise ValueError("Missing or empty chunk text")

    document_ids = {
        chunk["document_id"] for chunk in chunks
    }

    if len(document_ids) != 1:
        raise ValueError(
            "All chunks must belong to the same document"
        )

    document_id = next(iter(document_ids))

    chunk_ids = [
        str(chunk["chunk_id"]) for chunk in chunks
    ]

    if len(chunk_ids) != len(set(chunk_ids)):
        raise ValueError("Duplicate chunk_id detected")

    existing_ids = get_existing_points(document_id)
    new_ids = set(chunk_ids)

    # Generate and insert embeddings in batches
    for start in range(0, len(chunks), BATCH_SIZE):

        batch = chunks[start:start + BATCH_SIZE]

        texts = [
            chunk["text"] for chunk in batch
        ]

        vectors = generate_embeddings(texts)

        if len(vectors) != len(batch):
            raise ValueError(
                "Embedding count does not match chunk count"
            )

        points = []

        for chunk, vector in zip(batch, vectors):

            if len(vector) != VECTOR_SIZE:
                raise ValueError(
                    "Invalid embedding dimension"
                )

            points.append(
                models.PointStruct(
                    id=chunk["chunk_id"],
                    vector=vector,
                    payload=chunk
                )
            )

        result = client.upsert(
            collection_name=COLLECTION_NAME,
            points=points,
            wait=True
        )

        if result.status != models.UpdateStatus.COMPLETED:
            raise RuntimeError(
                "Qdrant upsert was not completed"
            )

    # Delete obsolete chunks only after successful upserts
    obsolete_ids = existing_ids - new_ids

    if obsolete_ids:

        result = client.delete(
            collection_name=COLLECTION_NAME,
            points_selector=models.PointIdsList(
                points=list(obsolete_ids)
            ),
            wait=True
        )

        if result.status != models.UpdateStatus.COMPLETED:
            raise RuntimeError(
                "Qdrant deletion was not completed"
            )

    logger.info("Document indexing completed")
    logger.info("Chunks inserted or updated: %d", len(chunks))
    logger.info("Obsolete chunks deleted: %d", len(obsolete_ids))

    return {
        "document_id": document_id,
        "indexed": len(chunks),
        "deleted": len(obsolete_ids)
    }


def delete_document(document_id):
    """Delete all chunks belonging to a document."""

    if not document_id:
        raise ValueError("document_id must not be empty")

    result = client.delete(
        collection_name=COLLECTION_NAME,
        points_selector=models.FilterSelector(
            filter=models.Filter(
                must=[
                    models.FieldCondition(
                        key="document_id",
                        match=models.MatchValue(
                            value=document_id
                        )
                    )
                ]
            )
        ),
        wait=True
    )

    if result.status != models.UpdateStatus.COMPLETED:
        raise RuntimeError(
            "Qdrant document deletion was not completed"
        )

    logger.info("Document vector deletion completed")

    return {
        "document_id": document_id,
        "success": True
    }


def index_chunks_file(
    file_path="data/processed/chunks.json"
):
    """Load the chunks JSON and index all documents."""

    path = Path(file_path)

    with path.open("r", encoding="utf-8") as file:
        chunks = json.load(file)

    if not isinstance(chunks, list):
        raise ValueError(
            "chunks.json must contain a JSON list"
        )

    create_collection()

    documents = {}

    for chunk in chunks:

        documents.setdefault(
            chunk["document_id"], []
        ).append(chunk)

    results = []

    for document_chunks in documents.values():

        result = index_document(document_chunks)
        results.append(result)

    return results



def get_document_payloads(document_id):
    """Retrieve actual point payloads for one document."""

    payloads = {}
    offset = None

    while True:

        points, next_offset = client.scroll(
            collection_name=COLLECTION_NAME,
            scroll_filter=models.Filter(
                must=[
                    models.FieldCondition(
                        key="document_id",
                        match=models.MatchValue(
                            value=document_id
                        )
                    )
                ]
            ),
            limit=256,
            offset=offset,
            with_payload=True,
            with_vectors=False,
        )

        for point in points:

            point_id = str(point.id)

            if point_id in payloads:
                raise RuntimeError(
                    "Duplicate Qdrant point"
                )

            payloads[point_id] = point.payload

        if next_offset is None:
            break

        offset = next_offset

    return payloads


def ensure_chunk_ownership(document_id, chunk_ids):
    """Reject point IDs already owned by another document."""

    for start in range(0, len(chunk_ids), 256):

        batch = chunk_ids[start:start + 256]

        points = client.retrieve(
            collection_name=COLLECTION_NAME,
            ids=batch,
            with_payload=True,
            with_vectors=False,
        )

        for point in points:

            payload = point.payload or {}

            if payload.get("document_id") != document_id:
                raise ValueError(
                    "Chunk ID belongs to another document"
                )



def get_all_document_payloads():
    """Retrieve actual payloads grouped by document ID."""

    documents = {}
    seen_ids = set()
    offset = None

    while True:

        points, next_offset = client.scroll(
            collection_name=COLLECTION_NAME,
            limit=256,
            offset=offset,
            with_payload=True,
            with_vectors=False,
        )

        for point in points:

            point_id = str(point.id)

            if point_id in seen_ids:
                raise RuntimeError(
                    "Duplicate Qdrant point."
                )

            seen_ids.add(point_id)

            payload = point.payload

            if not isinstance(payload, dict):
                raise RuntimeError(
                    "Invalid Qdrant payload."
                )

            document_id = payload.get("document_id")

            if (
                not isinstance(document_id, str)
                or not document_id.strip()
            ):
                raise RuntimeError(
                    "Missing document ownership."
                )

            documents.setdefault(
                document_id, {}
            )[point_id] = payload

        if next_offset is None:
            break

        offset = next_offset

    return documents


if __name__ == "__main__":
    index_chunks_file()
