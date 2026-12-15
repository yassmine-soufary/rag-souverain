
from pathlib import Path
from chunker import chunk_pages
from minio_client import download_document
from extractors.pdf_extractor import extract_pdf

filename = "S05 Cours Introduction Kubernetes.pdf"

download_dir = Path("tmp")
download_dir.mkdir(exist_ok=True)

local_path = download_dir / filename

download_document(filename, str(local_path))

pages = extract_pdf(local_path)

print("Nombre de pages :", len(pages))

for page in pages[:2]:
    print(f"\n--- Page {page['page']} ---")
    print(page["text"][:1000])

chunks = chunk_pages(pages)

print("\nNombre total de chunks :", len(chunks))

for chunk in chunks[:3]:
    print(f"\n--- Chunk {chunk['chunk_id']} ---")
    print("Source :", chunk["source"])
    print("Page :", chunk["page"])
    print("Texte :", chunk["text"][:300])