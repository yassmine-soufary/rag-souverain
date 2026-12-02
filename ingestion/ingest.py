
import json
import os

from pathlib import Path
from tempfile import TemporaryDirectory
from datetime import datetime

from minio_client import (
    list_documents,
    download_document,
    get_document_metadata
)

from extractors.pdf_extractor import extract_pdf
from extractors.docx_extractor import extract_docx
from extractors.txt_extractor import extract_txt

from chunker import chunk_pages
from chunk_optimizer import optimize_chunks

from tokenizer_utils import count_passage_tokens

from config import (
    CHUNK_MAX_TOKENS,
    CHUNK_OVERLAP_TOKENS,
    CHUNK_MIN_TOKENS,
    MODEL_MAX_TOKENS
)


# Configuration exprimee en tokens
CHUNK_SIZE = CHUNK_MAX_TOKENS
OVERLAP = CHUNK_OVERLAP_TOKENS
MIN_CHUNK_SIZE = CHUNK_MIN_TOKENS

ROOT = Path(__file__).resolve().parents[1]

OUTPUT_DIR = ROOT / "data" / "processed"
OUTPUT_FILE = OUTPUT_DIR / "chunks.json"

SUPPORTED_EXTENSIONS = {
    ".pdf",
    ".docx",
    ".txt"
}

REQUIRED_METADATA = [
    "document_id",
    "filename",
    "storage_key",
    "owner_id",
    "collection",
    "date"
]


def validate_metadata(metadata):

    # Refuser les documents sans metadonnees completes
    for field in REQUIRED_METADATA:

        if not metadata.get(field):
            return False

    # Respecter la convention commune
    if metadata["document_id"] != metadata["storage_key"]:
        return False

    # Verifier le nom du fichier
    filename = metadata["filename"]

    if not filename or any(
        c in filename for c in ("/", "\\", "\x00")
    ):
        return False

    # Verifier la date UTC
    try:

        date = datetime.fromisoformat(
            metadata["date"]
        )

        if date.utcoffset() is None:
            return False

        if date.utcoffset().total_seconds() != 0:
            return False

    except (ValueError, TypeError):

        return False

    return True


def extract_document(file_path):

    extension = Path(file_path).suffix.lower()

    if extension == ".pdf":

        return extract_pdf(file_path)

    elif extension == ".docx":

        return extract_docx(file_path)

    elif extension == ".txt":

        return extract_txt(file_path)

    raise ValueError(
        f"Format non supporte : {extension}"
    )


def enrich_chunk(chunk, metadata):

    text = chunk["text"]

    token_count = count_passage_tokens(text)

    # Verifier la limite reelle du modele
    if token_count > MODEL_MAX_TOKENS:

        raise ValueError(
            f"Chunk depassant la limite E5 : "
            f"{token_count} tokens"
        )

    # Verifier notre budget de chunking
    if token_count > CHUNK_MAX_TOKENS:

        raise ValueError(
            f"Chunk depassant le budget : "
            f"{token_count} tokens"
        )

    chunk.update({

        "document_id": metadata["document_id"],

        "filename": metadata["filename"],

        "source": metadata["filename"],

        "storage_key": metadata["storage_key"],

        "owner_id": metadata["owner_id"],

        "collection": metadata["collection"],

        "date": metadata["date"],

        "char_count": len(text),

        "token_count": token_count

    })

    return chunk


def save_chunks_atomic(chunks):

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    temporary_file = OUTPUT_DIR / "chunks.json.tmp"

    with temporary_file.open(
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            chunks,
            file,
            ensure_ascii=False,
            indent=2
        )

    # Remplacement atomique du fichier final
    os.replace(
        temporary_file,
        OUTPUT_FILE
    )


def ingest_documents():

    documents = list_documents()

    print("Documents trouves dans MinIO :", len(documents))

    all_chunks = []

    processed_documents = 0
    skipped_documents = 0

    total_before = 0
    total_after = 0

    with TemporaryDirectory() as directory:

        for storage_key in documents:

            print(f"\nTraitement : {storage_key}")

            # 1. Recuperer les metadonnees MinIO
            metadata = get_document_metadata(storage_key)

            # 2. Verifier les metadonnees
            if not validate_metadata(metadata):

                print(
                    "[SKIP] Metadonnees absentes "
                    "ou invalides"
                )

                skipped_documents += 1
                continue

            filename = metadata["filename"]
            extension = Path(filename).suffix.lower()

            if extension not in SUPPORTED_EXTENSIONS:

                print("[SKIP] Format non supporte")

                skipped_documents += 1
                continue

            print("Document ID :", metadata["document_id"])
            print("Proprietaire :", metadata["owner_id"])
            print("Collection :", metadata["collection"])

            # 3. Telecharger dans un dossier temporaire
            file_path = Path(directory) / (
                f"document_{processed_documents}{extension}"
            )

            download_document(
                storage_key,
                str(file_path)
            )

            # 4. Extraction structuree
            pages = extract_document(str(file_path))

            print("Pages / sections :", len(pages))

            # 5. Advanced Chunking
            chunks = chunk_pages(
                pages,
                chunk_size=CHUNK_SIZE,
                overlap=OVERLAP,
                document_id=metadata["document_id"]
            )

            before = len(chunks)

            # 6. Optimisation des fragments
            chunks = optimize_chunks(
                chunks,
                chunk_size=CHUNK_SIZE,
                min_size=MIN_CHUNK_SIZE
            )

            after = len(chunks)

            # 7. Enrichissement des chunks
            for chunk in chunks:

                chunk = enrich_chunk(
                    chunk,
                    metadata
                )

                all_chunks.append(chunk)

            processed_documents += 1

            total_before += before
            total_after += after

            print("Chunks avant optimisation :", before)
            print("Chunks apres optimisation :", after)
            print("Fragments fusionnes :", before - after)

    # 8. Verifier l'unicite des identifiants
    chunk_ids = [
        chunk["chunk_id"]
        for chunk in all_chunks
    ]

    if len(chunk_ids) != len(set(chunk_ids)):

        raise ValueError(
            "Identifiants de chunks dupliques"
        )

    # 9. Generer le JSON final
    save_chunks_atomic(all_chunks)

    print("\n========== RESUME ==========")

    print("Objets MinIO :", len(documents))

    print(
        "Documents traites :",
        processed_documents
    )

    print(
        "Documents ignores :",
        skipped_documents
    )

    print(
        "Chunks avant optimisation :",
        total_before
    )

    print(
        "Chunks apres optimisation :",
        total_after
    )

    print(
        "Reduction totale :",
        total_before - total_after
    )

    print("Fichier genere :", OUTPUT_FILE)

    print("============================")

    return all_chunks


if __name__ == "__main__":

    ingest_documents()
