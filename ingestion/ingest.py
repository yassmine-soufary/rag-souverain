
import json
from pathlib import Path

from minio_client import list_documents, download_document
from extractors.pdf_extractor import extract_pdf
from extractors.docx_extractor import extract_docx
from extractors.txt_extractor import extract_txt
from chunker import chunk_pages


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
        raise ValueError(f"Format non supporté : {extension}")


def ingest_documents():
    """Télécharge, extrait et découpe les documents MinIO."""

    documents = list_documents()
    all_chunks = []

    print(f"Documents trouvés dans MinIO : {len(documents)}")

    for filename in documents:

        extension = Path(filename).suffix.lower()

        if extension not in SUPPORTED_EXTENSIONS:
            print(f"Format non pris en charge : {filename}")
            continue

        print(f"\nTraitement : {filename}")

        # Chemin local du document
        local_path = DOWNLOAD_DIR / filename
        local_path.parent.mkdir(parents=True, exist_ok=True)

        # Télécharger depuis MinIO
        download_document(filename, str(local_path))

        # Extraire le texte
        pages = extract_document(local_path, extension)

        # Découper le texte en chunks
        chunks = chunk_pages(
            pages,
            chunk_size=800,
            overlap=100,
            document_id=filename
        )

        # Ajouter les métadonnées
        for chunk in chunks:
            chunk["source"] = filename
            chunk["document_id"] = filename

        all_chunks.extend(chunks)

        print(f"Pages / sections : {len(pages)}")
        print(f"Chunks générés : {len(chunks)}")

    # Sauvegarder les chunks en JSON
    output_path = OUTPUT_DIR / "chunks.json"

    with open(output_path, "w", encoding="utf-8") as file:
        json.dump(
            all_chunks,
            file,
            ensure_ascii=False,
            indent=2
        )

    print("\n========== RÉSUMÉ ==========")
    print(f"Documents trouvés : {len(documents)}")
    print(f"Total chunks : {len(all_chunks)}")
    print(f"Fichier généré : {output_path}")
    print("============================")


if __name__ == "__main__":
    ingest_documents()
