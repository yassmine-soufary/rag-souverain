
from pathlib import Path
import re

from docx import Document
from docx.text.paragraph import Paragraph
from docx.table import Table
from docx.oxml.ns import qn


def classify_paragraph(paragraph):

    text = paragraph.text.strip()
    style = paragraph.style.name.lower() if paragraph.style else ""

    # Detection des titres selon les styles Word
    if style.startswith(("heading", "titre")) or style == "title":
        return "heading"

    # Detection du niveau hierarchique
    properties = paragraph._p.pPr

    if properties is not None:
        outline = properties.find(qn("w:outlineLvl"))

        if outline is not None:
            level = int(outline.get(qn("w:val"), "9"))

            if level < 9:
                return "heading"

    # Detection des listes Word
    if "list" in style or "liste" in style:
        return "list_item"

    if properties is not None and properties.numPr is not None:
        return "list_item"

    # Detection des listes ecrites manuellement
    if re.match(r"^[•●▪✓✔➔–-]\s*", text):
        return "list_item"

    return "paragraph"


def extract_docx(file_path):

    document = Document(file_path)
    source = Path(file_path).name

    blocks = []
    current_section = None

    # Respecter l'ordre des paragraphes et tableaux
    for element in document.element.body:

        if element.tag == qn("w:p"):

            paragraph = Paragraph(element, document)
            text = paragraph.text.strip()

            if not text:
                continue

            block_type = classify_paragraph(paragraph)

            if block_type == "heading":
                current_section = text

            blocks.append({
                "text": text,
                "type": block_type,
                "section": current_section,
                "style": paragraph.style.name if paragraph.style else None,
                "bbox": None
            })

        elif element.tag == qn("w:tbl"):

            table = Table(element, document)
            rows = []

            for row in table.rows:

                cells = [
                    cell.text.strip().replace("\n", " ")
                    for cell in row.cells
                ]

                rows.append(cells)

            table_text = "\n".join(
                " | ".join(row)
                for row in rows
            )

            if table_text.strip():

                blocks.append({
                    "text": table_text,
                    "type": "table",
                    "section": current_section,
                    "rows": rows,
                    "bbox": None
                })

    return [{
        "text": "\n\n".join(block["text"] for block in blocks),
        "source": source,
        "page": None,
        "section": current_section,
        "blocks": blocks
    }]
