
from qdrant_client import QdrantClient, models

from ingestion.embeddings import generate_embeddings


# Qdrant configuration
QDRANT_URL = "http://localhost:6333"
COLLECTION_NAME = "documents"

# Number of results
DEFAULT_TOP_K = 5

client = QdrantClient(url=QDRANT_URL)


def retrieve_chunks(question, document_ids, top_k=DEFAULT_TOP_K):
    """
    Search for relevant chunks in Qdrant.

    Args:
        question: User's question.
        document_ids: List of authorized document IDs.
        top_k: Maximum number of results.

    Returns:
        List of relevant chunks with their metadata and scores.
    """

    # Security: never search all documents
    if not document_ids:
        return []

    if not isinstance(question, str) or not question.strip():
        raise ValueError("Question must not be empty")

    if top_k < 1:
        raise ValueError("top_k must be greater than zero")

    # Generate query embedding
    query_vector = generate_embeddings(
        [question],
        is_query=True
    )[0]

    # Filter authorized documents only
    document_filter = models.Filter(
        must=[
            models.FieldCondition(
                key="document_id",
                match=models.MatchAny(any=document_ids)
            )
        ]
    )

    # Search in Qdrant
    response = client.query_points(
        collection_name=COLLECTION_NAME,
        query=query_vector,
        query_filter=document_filter,
        limit=top_k,
        with_payload=True,
        with_vectors=False
    )

    results = []

    for point in response.points:
        payload = point.payload or {}

        results.append({
            "chunk_id": str(point.id),
            "text": payload.get("text", ""),
            "score": point.score,
            "document_id": payload.get("document_id"),
            "filename": payload.get("filename"),
            "page": payload.get("page"),
            "pages": payload.get("pages", []),
            "page_start": payload.get("page_start"),
            "page_end": payload.get("page_end"),
            "section": payload.get("section")
        })

    return results
