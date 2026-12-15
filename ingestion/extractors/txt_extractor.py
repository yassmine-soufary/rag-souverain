
from pathlib import Path
import re


def classify_line(line):

    # Titres Markdown
    if re.match(r"^#{1,6}\s+\S", line):
        return "heading"

    # Titres numerotes : 1.2, 2.1.3...
    if (
        re.match(r"^\d+(?:\.\d+)+\.?\s+\S", line)
        and len(line) <= 120
    ):
        return "heading"

    # Listes non numerotees ou numerotees
    if re.match(r"^(?:[-*+•✓]\s+|\d+[.)]\s+)", line):
        return "list_item"

    return "paragraph"


def extract_txt(file_path):

    source = Path(file_path).name
    text = Path(file_path).read_text(encoding="utf-8-sig")

    blocks = []
    current_section = None
    paragraph_lines = []

    def flush_paragraph():

        if paragraph_lines:

            blocks.append({
                "text": "\n".join(paragraph_lines),
                "type": "paragraph",
                "section": current_section,
                "bbox": None
            })

            paragraph_lines.clear()

    for raw_line in text.splitlines():

        line = raw_line.strip()

        if not line:
            flush_paragraph()
            continue

        block_type = classify_line(line)

        if block_type == "heading":

            flush_paragraph()

            current_section = re.sub(
                r"^#{1,6}\s+", "", line
            ).strip()

            blocks.append({
                "text": current_section,
                "type": "heading",
                "section": current_section,
                "bbox": None
            })

        elif block_type == "list_item":

            flush_paragraph()

            blocks.append({
                "text": line,
                "type": "list_item",
                "section": current_section,
                "bbox": None
            })

        else:
            paragraph_lines.append(line)

    flush_paragraph()

    return [{
        "text": "\n\n".join(block["text"] for block in blocks),
        "source": source,
        "page": None,
        "section": current_section,
        "blocks": blocks
    }]
