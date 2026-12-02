
import re


def reconstruct_headings(pages):

    reconstructed = 0

    for page in pages:

        blocks = page.get("blocks", [])
        result = []

        page_width = page.get("page_width", 720)
        page_height = page.get("page_height", 540)

        index = 0

        while index < len(blocks):

            current = blocks[index]

            text = " ".join(
                current["text"].split()
            )

            # Detection des numeros de section
            # Exemple : 5.5 ou 2.1.3
            is_section_number = bool(
                re.fullmatch(
                    r"\d+(?:\.\d+)+\.?",
                    text
                )
            )

            if (
                is_section_number
                and current["type"] not in ("header", "footer")
                and index + 1 < len(blocks)
            ):

                following = blocks[index + 1]

                next_text = " ".join(
                    following["text"].split()
                )

                current_bbox = current.get("bbox")
                next_bbox = following.get("bbox")

                close_position = False

                # Analyse geometrique des blocs
                if current_bbox and next_bbox:

                    vertical_gap = (
                        next_bbox[1] - current_bbox[3]
                    )

                    current_center = (
                        current_bbox[0] + current_bbox[2]
                    ) / 2

                    next_center = (
                        next_bbox[0] + next_bbox[2]
                    ) / 2

                    # Alignement a gauche
                    left_aligned = (
                        abs(
                            current_bbox[0] - next_bbox[0]
                        ) <= page_width * 0.05
                    )

                    # Alignement au centre
                    center_aligned = (
                        abs(
                            current_center - next_center
                        ) <= page_width * 0.05
                    )

                    # Proximite spatiale
                    close_position = (
                        -page_height * 0.02
                        <= vertical_gap
                        <= page_height * 0.12
                        and (left_aligned or center_aligned)
                    )

                # Verification du contenu et de la typographie
                valid_title = (
                    following["type"] in (
                        "heading", "paragraph"
                    )
                    and 3 <= len(next_text) <= 120
                    and not next_text.endswith((".", ";"))
                    and following.get("font_size", 0) >=
                        current.get("font_size", 0) * 0.8
                )

                # Reconstruction du titre
                if close_position and valid_title:

                    combined = current.copy()

                    combined["text"] = (
                        text + " " + next_text
                    )

                    combined["type"] = "heading"

                    combined["section"] = combined["text"]

                    combined["bbox"] = [
                        min(current_bbox[0], next_bbox[0]),
                        min(current_bbox[1], next_bbox[1]),
                        max(current_bbox[2], next_bbox[2]),
                        max(current_bbox[3], next_bbox[3])
                    ]

                    # Conservation des blocs originaux
                    combined["original_blocks"] = [
                        current.copy(),
                        following.copy()
                    ]

                    result.append(combined)

                    reconstructed += 1
                    index += 2
                    continue

            result.append(current)
            index += 1

        page["blocks"] = result

    return reconstructed
