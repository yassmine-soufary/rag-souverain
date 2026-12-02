
from collections import defaultdict
import unicodedata


def normalize(text):

    text = unicodedata.normalize("NFKC", text)

    return " ".join(text.split()).casefold()


def clean_repeated_headers(
    pages,
    min_pages=3,
    top_ratio=0.25,
    position_tolerance=0.04
):

    occurrences = defaultdict(list)

    # 1. Identifier les blocs candidats
    for page in pages:

        height = page.get("page_height")

        if not height:
            continue

        for block in page.get("blocks", []):

            bbox = block.get("bbox")

            if not bbox:
                continue

            if block["type"] not in ("heading", "header"):
                continue

            text = normalize(block["text"])

            if not text or len(text) > 150:
                continue

            position = bbox[1] / height

            if position <= top_ratio:

                occurrences[text].append({
                    "page": page["page"],
                    "position": position,
                    "block": block
                })

    # 2. Detecter les repetitions spatiales
    removed = 0

    for text, items in occurrences.items():

        for item in items:

            matching = [
                other
                for other in items
                if abs(
                    other["position"] - item["position"]
                ) <= position_tolerance
            ]

            distinct_pages = {
                other["page"]
                for other in matching
            }

            if len(distinct_pages) >= min_pages:

                block = item["block"]

                if block["type"] != "header":

                    block["original_type"] = block["type"]
                    block["type"] = "header"
                    block["repeated"] = True

                    removed += 1

    # 3. Recalculer les sections apres nettoyage
    current_section = None

    for page in pages:

        clean_text = []

        for block in page.get("blocks", []):

            if block["type"] == "heading":

                current_section = " ".join(
                    block["text"].split()
                )

            block["section"] = current_section

            if block["type"] not in ("header", "footer"):

                clean_text.append(block["text"])

        page["text"] = "\n\n".join(clean_text)
        page["section"] = current_section

    return removed
