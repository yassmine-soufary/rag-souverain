
import json

from pathlib import Path
from datetime import datetime
from uuid import UUID
from collections import Counter

from tokenizer_utils import count_passage_tokens

from config import (
    CHUNK_MAX_TOKENS,
    MODEL_MAX_TOKENS
)


REQUIRED_FIELDS = {
    "chunk_id",
    "chunk_index",
    "document_id",
    "filename",
    "source",
    "storage_key",
    "owner_id",
    "collection",
    "date",
    "text",
    "section",
    "page",
    "pages",
    "page_start",
    "page_end",
    "char_count",
    "token_count"
}


def run_tests():

    path = Path("data/processed/chunks.json")

    with path.open(encoding="utf-8") as file:

        chunks = json.load(file)

    assert isinstance(chunks, list)
    assert len(chunks) > 0

    print("[OK] Fichier JSON valide")

    chunk_ids = set()

    for chunk in chunks:

        # Verification du schema
        assert REQUIRED_FIELDS.issubset(chunk.keys())

        # Identifiant de chunk compatible Qdrant
        UUID(chunk["chunk_id"])

        assert chunk["chunk_id"] not in chunk_ids

        chunk_ids.add(chunk["chunk_id"])

        # Convention document_id
        assert chunk["document_id"] == chunk["storage_key"]

        uuid_part, filename = (
            chunk["document_id"].split("_", 1)
        )

        UUID(uuid_part)

        assert filename == chunk["filename"]

        assert chunk["source"] == chunk["filename"]

        # Metadonnees de securite
        assert chunk["owner_id"]
        assert chunk["collection"]

        # Date UTC
        date = datetime.fromisoformat(chunk["date"])

        assert date.utcoffset() is not None
        assert date.utcoffset().total_seconds() == 0

        # Contenu
        assert chunk["text"].strip()

        assert chunk["char_count"] == len(chunk["text"])

        # Validation E5
        assert chunk["token_count"] == count_passage_tokens(
            chunk["text"]
        )

        assert chunk["token_count"] <= CHUNK_MAX_TOKENS
        assert chunk["token_count"] <= MODEL_MAX_TOKENS

        # Citations
        if chunk["pages"]:

            assert all(
                isinstance(page, int) and page > 0
                for page in chunk["pages"]
            )

            assert chunk["page_start"] == min(chunk["pages"])
            assert chunk["page_end"] == max(chunk["pages"])
            assert chunk["page"] in chunk["pages"]

        else:

            assert chunk["page"] is None
            assert chunk["page_start"] is None
            assert chunk["page_end"] is None

    print("[OK] Tous les champs obligatoires presents")
    print("[OK] UUID des chunks valides et uniques")
    print("[OK] Document ID compatible avec FastAPI")
    print("[OK] Proprietaires et collections presents")
    print("[OK] Dates UTC valides")
    print("[OK] References des pages valides")
    print("[OK] Nombre de caracteres correct")
    print("[OK] Nombre de tokens E5 correct")
    print("[OK] Aucun depassement du budget E5")

    document_counts = Counter(
        chunk["filename"]
        for chunk in chunks
    )

    print("\n===== CORPUS FINAL =====")

    print("Total chunks :", len(chunks))

    print(
        "Total documents :",
        len({
            chunk["document_id"]
            for chunk in chunks
        })
    )

    print(
        "Tokens maximum :",
        max(chunk["token_count"] for chunk in chunks)
    )

    print("\n===== CHUNKS PAR DOCUMENT =====")

    for filename, count in document_counts.items():

        print(f"{filename} : {count}")

    print("\nTous les tests sont passes.")


if __name__ == "__main__":

    run_tests()
