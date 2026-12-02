
def optimize_chunks(chunks, chunk_size=800, min_size=100):

    if not 0 < min_size <= chunk_size:
        raise ValueError("Parametres invalides")

    optimized = []

    for chunk in chunks:

        current = chunk.copy()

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

        # Fusion entre deux pages consecutives
        consecutive_pages = (
            previous["page_end"] is not None
            and current["page_start"] is not None
            and current["page_start"]
            == previous["page_end"] + 1
        )

        # Au moins un petit fragment
        small_fragment = (
            len(previous["text"]) < min_size
            or len(current["text"]) < min_size
        )

        combined_text = (
            previous["text"]
            + "\n\n"
            + current["text"]
        )

        can_merge = (
            same_document
            and same_section
            and consecutive_pages
            and small_fragment
            and len(combined_text) <= chunk_size
        )

        if can_merge:

            previous["text"] = combined_text

            previous["char_count"] = len(
                combined_text
            )

            previous["pages"] = sorted(set(
                previous["pages"] + current["pages"]
            ))

            previous["page_end"] = current["page_end"]

            previous["merged_from"].extend(
                current["merged_from"]
            )

        else:
            optimized.append(current)

    return optimized
