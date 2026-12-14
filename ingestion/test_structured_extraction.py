
from pathlib import Path
from minio_client import download_document
from extractors.pdf_extractor import extract_pdf


filename = "S05 Cours Introduction Kubernetes.pdf"

local_path = Path("tmp") / filename
local_path.parent.mkdir(parents=True, exist_ok=True)

download_document(filename, str(local_path))

pages = extract_pdf(local_path)

total_blocks = sum(len(page["blocks"]) for page in pages)

total_headings = sum(
    block["type"] == "heading"
    for page in pages
    for block in page["blocks"]
)

print("\n===== EXTRACTION STRUCTUREE =====")
print("Nombre de pages :", len(pages))
print("Nombre de blocs :", total_blocks)
print("Nombre de titres detectes :", total_headings)

for page in pages[:5]:

    print(f"\n========== PAGE {page['page']} ==========")

    for block in page["blocks"]:

        print("\nType :", block["type"])
        print("Section :", block["section"])
        print("Taille police :", block["font_size"])
        print("Texte :", block["text"][:200])
