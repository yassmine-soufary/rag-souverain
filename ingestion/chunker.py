
def chunk_pages(pages, chunk_size=800, overlap=100):
    if chunk_size <= 0 or not 0 <= overlap < chunk_size:
        raise ValueError("Paramètres de chunking invalides")

    chunks = []
    step = chunk_size - overlap

    for page in pages:
        text = " ".join(page["text"].split())

        if not text:
            continue

        for start in range(0, len(text), step):
            content = text[start:start + chunk_size]

            if not content:
                continue

            chunks.append({
                "text": content,
                "source": page["source"],
                "page": page["page"],
                "chunk_id": len(chunks) + 1
            })

            if start + chunk_size >= len(text):
                break

    return chunks
