
import json
from pathlib import Path
from statistics import mean, median
from collections import Counter


CHUNKS_PATH = Path("data/processed/chunks.json")


def analyze_chunks():

    with open(CHUNKS_PATH, encoding="utf-8") as file:
        chunks = json.load(file)

    if not chunks:
        print("Aucun chunk disponible.")
        return

    lengths = [len(chunk["text"]) for chunk in chunks]

    very_short = []
    short = []
    medium = []
    large = []

    for chunk in chunks:

        size = len(chunk["text"])

        if size < 100:
            very_short.append(chunk)

        elif size < 300:
            short.append(chunk)

        elif size < 600:
            medium.append(chunk)

        else:
            large.append(chunk)

    total = len(chunks)

    print("\n===== CHUNK QUALITY ANALYSIS =====")

    print("Total chunks :", total)
    print("Taille minimale :", min(lengths))
    print("Taille maximale :", max(lengths))
    print("Taille moyenne :", round(mean(lengths), 2))
    print("Taille mediane :", median(lengths))

    print("\n===== DISTRIBUTION =====")

    categories = [
        ("Tres courts (< 100)", very_short),
        ("Courts (100-299)", short),
        ("Moyens (300-599)", medium),
        ("Grands (>= 600)", large)
    ]

    for label, items in categories:

        percentage = len(items) / total * 100

        print(
            f"{label}: "
            f"{len(items)} ({percentage:.2f}%)"
        )

    print("\n===== METADONNEES =====")

    missing_sections = sum(
        not chunk.get("section")
        for chunk in chunks
    )

    ids = [chunk["chunk_id"] for chunk in chunks]

    duplicate_ids = len(ids) - len(set(ids))

    texts = Counter(
        " ".join(chunk["text"].split()).casefold()
        for chunk in chunks
    )

    duplicate_texts = sum(
        count - 1
        for count in texts.values()
        if count > 1
    )

    print("Chunks sans section :", missing_sections)
    print("Identifiants dupliques :", duplicate_ids)
    print("Textes identiques :", duplicate_texts)

    print("\n===== CHUNKS TRES COURTS =====")

    for chunk in very_short[:15]:

        print("\nSource :", chunk["source"])
        print("Page :", chunk["page"])
        print("Section :", chunk.get("section"))
        print("Taille :", len(chunk["text"]))
        print("Texte :", chunk["text"])

    print("\n===== CHUNKS PAR DOCUMENT =====")

    documents = Counter(
        chunk["document_id"] for chunk in chunks
    )

    for document, count in documents.items():
        print(f"{document} : {count}")


if __name__ == "__main__":
    analyze_chunks()
