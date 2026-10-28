
from pathlib import Path
from docx import Document


def extract_docx(file_path):
    document = Document(file_path)

    paragraphs = [
        p.text.strip()
        for p in document.paragraphs
        if p.text.strip()
    ]

    return [{
        "text": "\n".join(paragraphs),
        "source": Path(file_path).name,
        "page": None
    }]
