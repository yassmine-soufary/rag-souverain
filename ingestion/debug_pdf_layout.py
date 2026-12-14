
from pathlib import Path
import pymupdf

from extractors.pdf_extractor import extract_pdf


PDF_PATH = Path(
    "tmp/S05 Cours Introduction Kubernetes.pdf"
)

TARGET_PAGES = [28, 32]


def inspect_raw_blocks():

    print("\n===== BLOCS PDF ORIGINAUX =====")

    with pymupdf.open(PDF_PATH) as document:

        for page_number in TARGET_PAGES:

            page = document[page_number - 1]

            print(f"\n===== PAGE {page_number} =====")

            print("Largeur :", page.rect.width)
            print("Hauteur :", page.rect.height)

            blocks = page.get_text(
                "dict",
                sort=True
            )["blocks"]

            for index, block in enumerate(blocks):

                if block["type"] != 0:
                    continue

                text = "\n".join(
                    "".join(
                        span["text"]
                        for span in line["spans"]
                    )
                    for line in block["lines"]
                ).strip()

                sizes = [
                    round(span["size"], 2)
                    for line in block["lines"]
                    for span in line["spans"]
                ]

                print(f"\nBloc : {index}")
                print("Texte :", repr(text))
                print("Tailles :", sorted(set(sizes)))
                print("BBox :", block["bbox"])


def inspect_processed_blocks():

    print("\n===== BLOCS APRES EXTRACTION =====")

    pages = extract_pdf(PDF_PATH)

    for page in pages:

        if page["page"] not in TARGET_PAGES:
            continue

        print(f"\n===== PAGE {page['page']} =====")

        for index, block in enumerate(page["blocks"]):

            print(f"\nBloc : {index}")
            print("Texte :", repr(block["text"]))
            print("Type :", block["type"])
            print("Section :", block.get("section"))
            print("Police :", block.get("font_size"))
            print("BBox :", block.get("bbox"))


if __name__ == "__main__":

    inspect_raw_blocks()
    inspect_processed_blocks()
