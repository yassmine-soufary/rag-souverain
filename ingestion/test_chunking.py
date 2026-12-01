
from chunker import chunk_pages, get_overlap


def create_page():

    return {
        "source": "test.pdf",
        "page": 1,
        "blocks": [
            {
                "type": "heading",
                "section": "Docker",
                "text": "Docker"
            },
            {
                "type": "paragraph",
                "section": "Docker",
                "text": (
                    "Docker permet de creer des conteneurs. "
                    "Il facilite le deploiement des applications. "
                ) * 20
            },
            {
                "type": "heading",
                "section": "Kubernetes",
                "text": "Kubernetes"
            },
            {
                "type": "paragraph",
                "section": "Kubernetes",
                "text": (
                    "Kubernetes orchestre les conteneurs. "
                    "Il gere la disponibilite des applications. "
                ) * 20
            },
            {
                "type": "footer",
                "section": "Kubernetes",
                "text": "PIED_DE_PAGE"
            }
        ]
    }


def run_tests():

    pages = [create_page()]

    chunks = chunk_pages(
        pages,
        chunk_size=200,
        overlap=30
    )

    assert chunks

    # Test 1 : respect de la taille maximale
    assert all(
        len(chunk["text"]) <= 200
        for chunk in chunks
    )

    print("[OK] Taille maximale respectee")

    # Test 2 : separation des sections
    for chunk in chunks:

        if chunk["section"] == "Docker":
            assert "Kubernetes" not in chunk["text"]

        if chunk["section"] == "Kubernetes":
            assert "Docker" not in chunk["text"]

    print("[OK] Sections correctement separees")

    # Test 3 : suppression du bruit
    assert all(
        "PIED_DE_PAGE" not in chunk["text"]
        for chunk in chunks
    )

    print("[OK] Pieds de page exclus")

    # Test 4 : identifiants uniques
    ids = [chunk["chunk_id"] for chunk in chunks]

    assert len(ids) == len(set(ids))

    print("[OK] Identifiants uniques")

    # Test 5 : identifiants reproductibles
    second_run = chunk_pages(pages, 200, 30)

    assert ids == [
        chunk["chunk_id"]
        for chunk in second_run
    ]

    print("[OK] Identifiants reproductibles")

    # Test 6 : documents differents
    other_chunks = chunk_pages(
        pages, 200, 30,
        document_id="autre_document.pdf"
    )

    assert not set(ids).intersection(
        chunk["chunk_id"] for chunk in other_chunks
    )

    print("[OK] Pas de collision entre documents")

    # Test 7 : overlap sans couper les mots
    assert get_overlap("alpha beta gamma", 10) == "beta gamma"
    assert get_overlap("alpha beta gamma", 0) == ""

    print("[OK] Overlap par mots")

    # Test 8 : metadonnees
    assert all(
        chunk["source"] == "test.pdf"
        and chunk["page"] == 1
        and chunk["section"] is not None
        for chunk in chunks
    )

    print("[OK] Metadonnees conservees")

    print("\nNombre de chunks :", len(chunks))
    print("Tous les tests sont passes.")


if __name__ == "__main__":
    run_tests()
