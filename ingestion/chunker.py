
import re
import uuid


def recursive_split(text, chunk_size):
    """Decoupage progressif : paragraphes, phrases, mots."""

    text = text.strip()

    if not text:
        return []

    if len(text) <= chunk_size:
        return [text]

    separators = [
        r"\n\s*\n",
        r"\n",
        r"(?<=[.!?؟])\s+",
        r"\s+"
    ]

    for separator in separators:

        parts = re.split(separator, text)
        parts = [part.strip() for part in parts if part.strip()]

        if len(parts) > 1:

            result = []

            for part in parts:
                result.extend(
                    recursive_split(part, chunk_size)
                )

            return result

    # Dernier recours : mot ou chaine trop longue
    return [
        text[i:i + chunk_size]
        for i in range(0, len(text), chunk_size)
    ]


def get_overlap(text, overlap):
    """Recuperer la fin du chunk sans couper les mots."""

    if overlap == 0:
        return ""

    words = text.split()
    selected = []

    for word in reversed(words):

        candidate = " ".join([word] + selected)

        if len(candidate) > overlap:
            break

        selected.insert(0, word)

    return " ".join(selected)


def merge_parts(parts, chunk_size, overlap):
    """Regrouper les fragments avec chevauchement."""

    chunks = []
    current = ""

    for part in parts:

        candidate = (
            current + "\n\n" + part
        ).strip()

        if len(candidate) <= chunk_size:
            current = candidate
            continue

        if current:

            chunks.append(current)

            available = max(
                0, chunk_size - len(part) - 2
            )

            context = get_overlap(
                current,
                min(overlap, available)
            )

            current = (
                context + "\n\n" + part
            ).strip()

        else:
            current = part

    if current:
        chunks.append(current)

    return chunks


def group_by_section(page):
    """Regrouper les blocs selon leur section."""

    blocks = page.get("blocks")

    # Compatibilite avec les anciens extracteurs
    if blocks is None:
        return [{
            "section": page.get("section"),
            "text": page.get("text", "")
        }]

    groups = []
    current_section = None
    texts = []

    for block in blocks:

        if block["type"] in ("header", "footer"):
            continue

        text = block["text"].strip()

        if not text:
            continue

        section = block.get("section")

        if texts and section != current_section:

            groups.append({
                "section": current_section,
                "text": "\n\n".join(texts)
            })

            texts = []

        current_section = section
        texts.append(text)

    if texts:
        groups.append({
            "section": current_section,
            "text": "\n\n".join(texts)
        })

    return groups


def chunk_pages(pages, chunk_size=800, overlap=100,
                document_id=None):

    if chunk_size <= 0 or not 0 <= overlap < chunk_size:
        raise ValueError("Parametres de chunking invalides")

    chunks = []

    for page in pages:

        source = page["source"]
        doc_id = document_id or source
        page_number = page["page"]

        groups = group_by_section(page)

        for group in groups:

            parts = recursive_split(
                group["text"],
                chunk_size
            )

            contents = merge_parts(
                parts,
                chunk_size,
                overlap
            )

            for content in contents:

                chunk_index = len(chunks) + 1

                unique_id = str(uuid.uuid5(
                    uuid.NAMESPACE_URL,
                    f"{doc_id}:{page_number}:{chunk_index}"
                ))

                chunks.append({
                    "chunk_id": unique_id,
                    "chunk_index": chunk_index,
                    "document_id": doc_id,
                    "text": content,
                    "source": source,
                    "page": page_number,
                    "section": group["section"],
                    "char_count": len(content)
                })

    return chunks
