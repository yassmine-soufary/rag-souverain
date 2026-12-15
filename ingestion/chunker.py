
import re
import uuid

from config import (
    CHUNK_MAX_TOKENS,
    CHUNK_OVERLAP_TOKENS,
    MODEL_MAX_TOKENS
)

from tokenizer_utils import (
    count_tokens,
    count_passage_tokens
)


def recursive_split(text, chunk_size):
    """Decoupage recursif selon le nombre de tokens."""

    text = text.strip()

    if not text:
        return []

    if count_passage_tokens(text) <= chunk_size:
        return [text]

    # Respecter la structure du document
    separators = [
        r"\n\s*\n",
        r"\n",
        r"(?<=[.!?؟])\s+",
        r"\s+"
    ]

    for separator in separators:

        parts = re.split(separator, text)

        parts = [
            part.strip()
            for part in parts
            if part.strip()
        ]

        if len(parts) > 1:

            result = []

            for part in parts:

                result.extend(
                    recursive_split(part, chunk_size)
                )

            return result

    # Dernier recours pour une chaine tres longue
    # Couper progressivement sans depasser le budget

    if len(text) <= 1:
        raise ValueError(
            "Budget insuffisant pour tokeniser le texte"
        )

    middle = len(text) // 2

    return (
        recursive_split(text[:middle], chunk_size)
        + recursive_split(text[middle:], chunk_size)
    )


def get_overlap(text, overlap):
    """Recuperer la fin du chunk en respectant les tokens."""

    if overlap <= 0:
        return ""

    words = text.split()

    selected = []

    for word in reversed(words):

        candidate = " ".join(
            [word] + selected
        )

        if count_tokens(candidate) > overlap:
            break

        selected.insert(0, word)

    return " ".join(selected)


def merge_parts(parts, chunk_size, overlap):
    """Regrouper les fragments selon le budget E5."""

    chunks = []

    current = ""

    for part in parts:

        candidate = (
            current + "\n\n" + part
        ).strip()

        if count_passage_tokens(candidate) <= chunk_size:

            current = candidate

            continue

        if current:

            chunks.append(current)

            context = get_overlap(
                current,
                overlap
            )

            # Reduire le contexte si necessaire
            # pour respecter la limite totale

            while context:

                candidate = (
                    context + "\n\n" + part
                ).strip()

                if (
                    count_passage_tokens(candidate)
                    <= chunk_size
                ):
                    break

                context = " ".join(
                    context.split()[1:]
                )

            current = (
                context + "\n\n" + part
            ).strip()

        else:

            current = part

        # Securite supplementaire
        if count_passage_tokens(current) > chunk_size:

            raise ValueError(
                "Chunk depassant le budget de tokens"
            )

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


def chunk_pages(
    pages,
    chunk_size=CHUNK_MAX_TOKENS,
    overlap=CHUNK_OVERLAP_TOKENS,
    document_id=None
):

    if not (
        count_passage_tokens("") < chunk_size
        <= MODEL_MAX_TOKENS
    ):
        raise ValueError(
            "Taille de chunk invalide"
        )

    if not 0 <= overlap < chunk_size:

        raise ValueError(
            "Overlap invalide"
        )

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

                token_count = count_passage_tokens(
                    content
                )

                if token_count > chunk_size:

                    raise ValueError(
                        "Limite E5 depassee"
                    )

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

                    "char_count": len(content),

                    "token_count": token_count

                })

    return chunks
