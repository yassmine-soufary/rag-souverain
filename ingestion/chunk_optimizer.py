
from config import (
    CHUNK_MAX_TOKENS,
    MODEL_MAX_TOKENS
)

from tokenizer_utils import (
    count_tokens,
    count_passage_tokens
)


def optimize_chunks(
    chunks,
    chunk_size=CHUNK_MAX_TOKENS,
    min_size=32
):

    if not 0 < min_size <= chunk_size <= MODEL_MAX_TOKENS:

        raise ValueError(
            "Parametres invalides"
        )

    optimized = []

    for chunk in chunks:

        current = chunk.copy()

        current["token_count"] = count_passage_tokens(
            current["text"]
        )

        if current["token_count"] > chunk_size:

            raise ValueError(
                "Chunk initial trop long"
            )

        # Conserver les references des pages
        current["pages"] = (
            [current["page"]]
            if current["page"] is not None
            else []
        )

        current["page_start"] = current["page"]

        current["page_end"] = current["page"]

        current["merged_from"] = [
            current["chunk_id"]
        ]

        if not optimized:

            optimized.append(current)

            continue

        previous = optimized[-1]

        # Verifier le document
        same_document = (
            previous["document_id"]
            == current["document_id"]
        )

        # Verifier la section
        same_section = (
            bool(previous.get("section"))
            and previous["section"]
            == current.get("section")
        )

        # Verifier les pages consecutives
        consecutive_pages = (
            previous["page_end"] is not None
            and current["page_start"] is not None
            and current["page_start"]
            == previous["page_end"] + 1
        )

        # Identifier les petits fragments en tokens
        small_fragment = (
            count_tokens(previous["text"]) < min_size
            or count_tokens(current["text"]) < min_size
        )

        combined_text = (
            previous["text"]
            + "\n\n"
            + current["text"]
        )

        combined_tokens = count_passage_tokens(
            combined_text
        )

        can_merge = (
            same_document
            and same_section
            and consecutive_pages
            and small_fragment
            and combined_tokens <= chunk_size
        )

        if can_merge:

            previous["text"] = combined_text

            previous["char_count"] = len(
                combined_text
            )

            previous["token_count"] = combined_tokens

            previous["pages"] = sorted(set(
                previous["pages"]
                + current["pages"]
            ))

            previous["page_end"] = current["page_end"]

            previous["merged_from"].extend(
                current["merged_from"]
            )

        else:

            optimized.append(current)

    return optimized
