from .layout_cleaner import clean_repeated_headers
from pathlib import Path
from statistics import median
import re
import pymupdf
from .heading_reconstructor import reconstruct_headings

def normalize_text(text):
    return " ".join(text.split())


def classify_block(text, font_size, normal_size, bbox,
                   page_height, page_number, line_count):

    clean_text = normalize_text(text)
    # Les commandes techniques ne sont pas des titres
    if re.match(
        r"^(?:[$>#]\s*)?"
        r"(?:kubectl|docker|helm|minikube|sudo|pip|git|curl|python)\s+",
        clean_text,
        re.IGNORECASE
    ):
        return "paragraph"

    # Position relative dans la page
    top = bbox[1] / page_height
    bottom = bbox[3] / page_height

    # 1. Detection des pieds de page
    if top > 0.85:
        if (
            re.search(r"©", clean_text)
            or re.fullmatch(r"\d+", clean_text)
            or re.search(r"20\d{2}\s*/\s*20\d{2}", clean_text)
        ):
            return "footer"

    # 2. Detection de l'auteur
    if page_number == 1:
        if re.match(
            r"^(Pr\.|Prof\.|Dr\.|Professeur\b)",
            clean_text,
            re.IGNORECASE
        ):
            return "author"

    # 3. Detection des listes
    if re.match(r"^[✓✔•●▪➔→◦–-]", clean_text):
        return "list_item"

    # 4. Detection des titres numerotes
    if (
        re.match(r"^\d+(?:\.\d+)+\.?\s+\S", clean_text)
        and len(clean_text) <= 150
        and line_count <= 3
    ):
        return "heading"

    # 5. Detection des en-tetes de chapitre
    if page_number > 2 and top < 0.15:
        if re.match(
            r"^(Ch\.?\s*\d+|Chapitre\s+\d+)",
            clean_text,
            re.IGNORECASE
        ):
            return "header"

    # 6. Eviter les phrases completes comme titres
    if clean_text.endswith((".", ";", "!")):
        return "paragraph"

    # 7. Detection typographique des titres
    if (
        font_size > normal_size * 1.2
        and len(clean_text) <= 120
        and line_count <= 3
        and top < 0.45
    ):
        return "heading"

    return "paragraph"


def extract_pdf(pdf_path):

    pages = []
    source = Path(pdf_path).name
    current_section = None

    with pymupdf.open(pdf_path) as document:

        for page_number, page in enumerate(document, start=1):

            blocks = page.get_text("dict", sort=True)["blocks"]

            font_sizes = [
                span["size"]
                for block in blocks
                if block["type"] == 0
                for line in block["lines"]
                for span in line["spans"]
                if span["text"].strip()
            ]

            normal_size = median(font_sizes) if font_sizes else 12

            structured_blocks = []
            page_text = []

            for block in blocks:

                if block["type"] != 0:
                    continue

                lines = []
                sizes = []

                for line in block["lines"]:

                    line_text = "".join(
                        span["text"]
                        for span in line["spans"]
                    ).strip()

                    if line_text:
                        lines.append(line_text)

                        sizes.extend(
                            span["size"]
                            for span in line["spans"]
                            if span["text"].strip()
                        )

                text = "\n".join(lines).strip()

                if not text:
                    continue

                font_size = median(sizes) if sizes else normal_size

                block_type = classify_block(
                    text=text,
                    font_size=font_size,
                    normal_size=normal_size,
                    bbox=block["bbox"],
                    page_height=page.rect.height,
                    page_number=page_number,
                    line_count=len(lines)
                )

                # Mettre a jour la section uniquement
                # lorsqu'un titre est detecte
                if block_type == "heading":
                    current_section = normalize_text(text)

                structured_blocks.append({
                    "text": text,
                    "type": block_type,
                    "section": current_section,
                    "font_size": round(font_size, 2),
                    "bbox": list(block["bbox"])
                })

                # Ne pas indexer les elements decoratifs
                if block_type not in ("header", "footer"):
                    page_text.append(text)

            pages.append({
                "text": "\n\n".join(page_text),
                "source": source,
                "page": page_number,
                "page_width": page.rect.width,
                "page_height": page.rect.height,
                "section": current_section,
                "blocks": structured_blocks
            })

    reconstructed = reconstruct_headings(pages)

    removed = clean_repeated_headers(pages)

    print(f"Titres reconstruits : {reconstructed}")
    print(f"En-tetes repetitifs detectes : {removed}")

    return pages
