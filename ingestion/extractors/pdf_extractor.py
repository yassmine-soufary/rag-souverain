
from pathlib import Path
import pymupdf

def extract_pdf(pdf_path):
    pages = []

    with pymupdf.open(pdf_path) as document:
        for page_number, page in enumerate(document, start=1):
            pages.append({
                "text": page.get_text(),
                "source": Path(pdf_path).name,
                "page": page_number
            })

    return pages
