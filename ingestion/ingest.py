
import json
from pathlib import Path

from minio_client import list_documents, download_document
from extractors.pdf_extractor import extract_pdf
from extractors.docx_extractor import extract_docx
from extractors.txt_extractor import extract_txt
from chunker import chunk_pages
from chunk_optimizer import optimize_chunks


# Parametres de chunking
CHUNK_SIZE = 800
OVERLAP = 100
MIN_CHUNK_SIZE = 100


# Dossiers de travail
DOWNLOAD_DIR = Path("tmp")
OUTPUT_DIR = Path("data/processed")

DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt"}


def extract_document(file_path, extension):
    """Extrait le texte selon le format du document."""

    if extension == ".pdf":
        return extract_pdf(file_path)

    elif extension == ".docx":
        return extract_docx(file_path)

    elif extension == ".txt":
        return extract_txt(file_path)

    else:
        raise ValueError(f"Format non supporte : {extension}")


def ingest_documents():
    """Pipeline avance d'ingestion documentaire."""

    documents = list_documents()
    all_chunks = []

    total_before_optimization = 0
    total_after_optimization = 0

    print(f"Documents trouves dans MinIO : {len(documents)}")

    for filename in documents:

        extension = Path(filename).suffix.lower()

        if extension not in SUPPORTED_EXTENSIONS:
            print(f"Format non pris en charge : {filename}")
            continue

        print(f"\nTraitement : {filename}")

        # 1. Telechargement depuis MinIO
        local_path = DOWNLOAD_DIR / filename
        local_path.parent.mkdir(parents=True, exist_ok=True)

        download_document(filename, str(local_path))

        # 2. Extraction structuree
        pages = extract_document(local_path, extension)

        # 3. Structure-aware + Recursive Chunking
        chunks = chunk_pages(
            pages,
            chunk_size=CHUNK_SIZE,
            overlap=OVERLAP,
            document_id=filename
        )

        # 4. Nombre de chunks avant optimisation
        before_optimization = len(chunks)

        # 5. Adaptive Chunk Merging
        chunks = optimize_chunks(
            chunks,
            chunk_size=CHUNK_SIZE,
            min_size=MIN_CHUNK_SIZE
        )

        after_optimization = len(chunks)

        total_before_optimization += before_optimization
        total_after_optimization += after_optimization

        # 6. Metadonnees
        for chunk in chunks:
            chunk["source"] = filename
            chunk["document_id"] = filename

        # 7. Ajouter les chunks optimises
        all_chunks.extend(chunks)

        print(f"Pages / sections : {len(pages)}")
        print(f"Chunks avant optimisation : {before_optimization}")
        print(f"Chunks apres optimisation : {after_optimization}")
        print(f"Fragments fusionnes : {before_optimization - after_optimization}")

    # 8. Sauvegarder les chunks en JSON
    output_path = OUTPUT_DIR / "chunks.json"

    with open(output_path, "w", encoding="utf-8") as file:

        json.dump(
            all_chunks,
            file,
            ensure_ascii=False,
            indent=2
        )

    print("\n========== RESUME ==========")
    print(f"Documents trouves : {len(documents)}")
    print(f"Chunks avant optimisation : {total_before_optimization}")
    print(f"Chunks apres optimisation : {total_after_optimization}")
    print(f"Reduction totale : {total_before_optimization - total_after_optimization}")
    print(f"Fichier genere : {output_path}")
    print("============================")


if __name__ == "__main__":
    ingest_documents()
