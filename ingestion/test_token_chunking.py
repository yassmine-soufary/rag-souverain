
from chunker import (
    chunk_pages,
    recursive_split,
    get_overlap,
    merge_parts
)

from chunk_optimizer import optimize_chunks

from tokenizer_utils import (
    count_tokens,
    count_passage_tokens
)


def make_page(text, page_number=1,
              section="Kubernetes"):

    return {
        "source": "test.pdf",
        "page": page_number,
        "section": section,
        "text": text,
        "blocks": [{
            "type": "paragraph",
            "section": section,
            "text": text
        }]
    }


def run_tests():

    budget = 384
    overlap = 48

    # TEST 1 : document francais long

    french_text = (
        "Kubernetes permet de deployer "
        "et gerer les conteneurs. "
        * 200
    )

    chunks = chunk_pages(
        [make_page(french_text)],
        chunk_size=budget,
        overlap=overlap,
        document_id="test-fr"
    )

    assert len(chunks) > 1

    assert all(
        count_passage_tokens(c["text"]) <= budget
        for c in chunks
    )

    print("[OK] Decoupage francais en tokens")

    # TEST 2 : document arabe

    arabic_text = (
        "يسمح كوبيرنيتيس بإدارة التطبيقات "
        "داخل الحاويات. "
        * 200
    )

    chunks_ar = chunk_pages(
        [make_page(arabic_text)],
        chunk_size=budget,
        overlap=overlap,
        document_id="test-ar"
    )

    assert len(chunks_ar) > 1

    assert all(
        c["token_count"] <= budget
        for c in chunks_ar
    )

    print("[OK] Decoupage arabe en tokens")

    # TEST 3 : chaine sans espaces

    long_string = "abcdef1234567890" * 500

    parts = recursive_split(
        long_string,
        budget
    )

    assert len(parts) > 1

    assert all(
        count_passage_tokens(part) <= budget
        for part in parts
    )

    assert "".join(parts) == long_string

    print("[OK] Gestion des chaines tres longues")

    # TEST 4 : overlap

    context = get_overlap(
        french_text,
        overlap
    )

    assert context

    assert count_tokens(context) <= overlap

    assert french_text.strip().endswith(context)

    print("[OK] Overlap limite a 48 tokens")

    # TEST 5 : overlap reel entre deux chunks

    part = (
        "Kubernetes orchestre les conteneurs. "
        * 40
    ).strip()

    merged_parts = merge_parts(
        [part, part],
        budget,
        overlap
    )

    assert len(merged_parts) == 2

    assert all(
        count_passage_tokens(c) <= budget
        for c in merged_parts
    )

    assert len(merged_parts[1]) > len(part)

    print("[OK] Overlap conserve entre chunks")

    # TEST 6 : conservation des sections

    page = make_page("Introduction a Kubernetes.")

    page["blocks"].append({
        "type": "paragraph",
        "section": "Docker",
        "text": "Docker permet la conteneurisation."
    })

    section_chunks = chunk_pages(
        [page],
        document_id="test-sections"
    )

    assert len(section_chunks) == 2

    assert section_chunks[0]["section"] == "Kubernetes"
    assert section_chunks[1]["section"] == "Docker"

    print("[OK] Sections conservees")

    # TEST 7 : fusion entre pages consecutives

    pages = [
        make_page("Introduction a Kubernetes.", 1),
        make_page("Les pods contiennent les conteneurs.", 2)
    ]

    initial = chunk_pages(
        pages,
        document_id="test-fusion"
    )

    optimized = optimize_chunks(
        initial,
        chunk_size=budget,
        min_size=32
    )

    assert len(initial) == 2
    assert len(optimized) == 1

    assert optimized[0]["pages"] == [1, 2]

    assert optimized[0]["page_start"] == 1
    assert optimized[0]["page_end"] == 2

    print("[OK] Fusion et references des pages")

    # TEST 8 : interdiction de fusionner deux sections

    different_sections = [
        make_page("Introduction a Kubernetes.", 1, "Kubernetes"),
        make_page("Introduction a Docker.", 2, "Docker")
    ]

    initial = chunk_pages(
        different_sections,
        document_id="test-no-merge"
    )

    optimized = optimize_chunks(initial)

    assert len(optimized) == 2

    print("[OK] Aucune fusion entre sections differentes")

    # TEST 9 : verifier le budget apres fusion

    for chunk in optimized:

        assert (
            chunk["token_count"]
            == count_passage_tokens(chunk["text"])
        )

        assert chunk["token_count"] <= budget

    print("[OK] Budget de tokens respecte")

    # TEST 10 : identifiants deterministes

    first = chunk_pages(
        [make_page(french_text)],
        document_id="stable-id"
    )

    second = chunk_pages(
        [make_page(french_text)],
        document_id="stable-id"
    )

    assert first == second

    print("[OK] Identifiants deterministes")

    print("\nTous les tests sont passes.")


if __name__ == "__main__":
    run_tests()
