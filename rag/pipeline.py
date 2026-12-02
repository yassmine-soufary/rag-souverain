
import requests

from rag.retriever import retrieve_chunks


# Ollama configuration
OLLAMA_URL = "http://localhost:11434/api/generate"
LLM_MODEL = "qwen2.5:1.5b"


def generate_answer(question, chunks):
    """
    Generate an answer using Ollama and retrieved chunks.
    """

    if not chunks:
        return (
            "Je ne trouve pas d'information pertinente "
            "dans les documents autorisés pour répondre "
            "à cette question."
        )

    # Build context from retrieved chunks
    context_parts = []

    for index, chunk in enumerate(chunks, start=1):

        context_parts.append(
            f"""
Passage {index}:
Document: {chunk.get('filename')}
Pages: {chunk.get('pages') or chunk.get('page')}
Contenu:
{chunk.get('text')}
"""
        )

    context = "\n".join(context_parts)

    # Build prompt
    prompt = f"""
Tu es un assistant intelligent spécialisé
dans les documents fournis.

Réponds à la question en français.

Règles :
- Utilise uniquement les informations du contexte.
- Ne crée pas de fausses informations.
- Si la réponse n'existe pas dans le contexte,
  indique que l'information est indisponible.
- Donne une réponse claire et structurée.

CONTEXTE :
{context}

QUESTION :
{question}

RÉPONSE :
"""

    # Send request to Ollama
    response = requests.post(
        OLLAMA_URL,
        json={
            "model": LLM_MODEL,
            "prompt": prompt,
            "stream": False
        },
        timeout=180
    )

    response.raise_for_status()

    result = response.json()

    return result.get("response", "").strip()


def build_sources(chunks):
    """
    Build unique source references from retrieved chunks.
    """

    sources = []
    seen = set()

    for chunk in chunks:

        document_id = chunk.get("document_id")
        filename = chunk.get("filename")

        if not document_id:
            continue

        pages = chunk.get("pages") or []

        if not pages and chunk.get("page") is not None:
            pages = [chunk["page"]]

        if not pages:
            pages = [None]

        for page in pages:

            key = (document_id, page)

            if key in seen:
                continue

            seen.add(key)

            source = {
                "document_id": document_id,
                "filename": filename,
                "page": page
            }

            if chunk.get("page_start") is not None:
                source["page_start"] = chunk["page_start"]

            if chunk.get("page_end") is not None:
                source["page_end"] = chunk["page_end"]

            sources.append(source)

    return sources


def query_rag(question, document_ids):
    """
    Complete RAG pipeline.

    1. Retrieve relevant chunks.
    2. Generate an answer with Ollama.
    3. Return the answer and its sources.
    """

    if not document_ids:
        return {
            "answer": (
                "Aucun document autorisé pour effectuer "
                "la recherche."
            ),
            "sources": []
        }

    # Step 1: Retrieve relevant chunks
    chunks = retrieve_chunks(
        question=question,
        document_ids=document_ids,
        top_k=5
    )

    # Step 2: Generate answer
    answer = generate_answer(
        question=question,
        chunks=chunks
    )

    # Step 3: Build sources
    sources = build_sources(chunks)

    # Step 4: Return API-compatible response
    return {
        "answer": answer,
        "sources": sources
    }