
from extractors.layout_cleaner import clean_repeated_headers


def test_repeated_headers():

    pages = []

    for number in range(1, 5):

        blocks = [
            {
                "text": "Chapitre Kubernetes",
                "type": "heading",
                "bbox": [20, 10, 200, 30]
            },
            {
                "text": f"Section technique {number}",
                "type": "heading",
                "bbox": [20, 100, 300, 130]
            },
            {
                "text": f"Explication technique {number}",
                "type": "paragraph",
                "bbox": [20, 200, 400, 250]
            }
        ]

        pages.append({
            "page": number,
            "page_height": 800,
            "blocks": blocks
        })

    removed = clean_repeated_headers(pages)

    assert removed == 4

    print("[OK] En-tetes repetitifs detectes")

    for page in pages:

        assert page["blocks"][0]["type"] == "header"

        assert "Chapitre Kubernetes" not in page["text"]

        assert page["blocks"][1]["type"] == "heading"

        assert page["blocks"][2]["section"] == (
            f"Section technique {page['page']}"
        )

        assert f"Explication technique {page['page']}" in (
            page["text"]
        )

    print("[OK] Titres utiles conserves")
    print("[OK] Sections correctement reconstruites")
    print("[OK] Contenu technique conserve")
    print("[OK] Blocs originaux conserves")


def test_non_repeated_heading():

    pages = [{
        "page": 1,
        "page_height": 800,
        "blocks": [{
            "text": "Introduction generale",
            "type": "heading",
            "bbox": [20, 10, 300, 40]
        }]
    }]

    removed = clean_repeated_headers(pages)

    assert removed == 0
    assert pages[0]["blocks"][0]["type"] == "heading"

    print("[OK] Titre non repetitif conserve")


if __name__ == "__main__":

    test_repeated_headers()
    test_non_repeated_heading()

    print("\nTous les tests sont passes.")
