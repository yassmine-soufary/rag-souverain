
from chunk_optimizer import optimize_chunks


def make_chunk(
    index, text, page,
    section="Kubernetes",
    document="cours.pdf"
):

    return {
        "chunk_id": f"chunk-{index}",
        "chunk_index": index,
        "document_id": document,
        "source": document,
        "text": text,
        "page": page,
        "section": section,
        "char_count": len(text)
    }


def run_tests():

    first = make_chunk(
        1, "Introduction au cluster.", 1
    )

    second = make_chunk(
        2,
        "Un cluster contient plusieurs noeuds. " * 5,
        2
    )

    # Test 1 : fusion entre pages
    result = optimize_chunks([first, second])

    assert len(result) == 1

    print("[OK] Fusion entre pages consecutives")

    # Test 2 : references des pages
    assert result[0]["pages"] == [1, 2]
    assert result[0]["page_start"] == 1
    assert result[0]["page_end"] == 2

    print("[OK] References des pages conservees")

    # Test 3 : tracabilite
    assert result[0]["merged_from"] == [
        "chunk-1", "chunk-2"
    ]

    print("[OK] Tracabilite conservee")

    # Test 4 : sections differentes
    other_section = make_chunk(
        3, "Introduction a Docker.", 2,
        section="Docker"
    )

    assert len(optimize_chunks(
        [first, other_section]
    )) == 2

    print("[OK] Sections differentes separees")

    # Test 5 : documents differents
    other_doc = make_chunk(
        4, "Architecture Kubernetes.", 2,
        document="autre.pdf"
    )

    assert len(optimize_chunks(
        [first, other_doc]
    )) == 2

    print("[OK] Documents differents separes")

    # Test 6 : pages non consecutives
    distant = make_chunk(
        5, "Architecture Kubernetes.", 8
    )

    assert len(optimize_chunks(
        [first, distant]
    )) == 2

    print("[OK] Pages eloignees non fusionnees")

    # Test 7 : taille maximale
    large = make_chunk(6, "A" * 790, 2)

    assert len(optimize_chunks(
        [first, large]
    )) == 2

    print("[OK] Taille maximale respectee")

    # Test 8 : contenu original conserve
    assert first["text"] in result[0]["text"]
    assert second["text"] in result[0]["text"]

    print("[OK] Contenu original conserve")

    print("\nTous les tests sont passes.")


if __name__ == "__main__":
    run_tests()
