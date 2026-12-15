
from extractors.heading_reconstructor import reconstruct_headings


def run_tests():

    pages = [{
        "page": 28,
        "blocks": [
            {
                "text": "5.5",
                "type": "heading",
                "font_size": 30,
                "bbox": [30, 100, 90, 130]
            },
            {
                "text": "L'architecture d'un cluster",
                "type": "paragraph",
                "font_size": 30,
                "bbox": [30, 140, 400, 175]
            },
            {
                "text": "Un cluster contient plusieurs noeuds.",
                "type": "paragraph",
                "font_size": 12,
                "bbox": [30, 200, 400, 220]
            }
        ]
    }]

    count = reconstruct_headings(pages)

    blocks = pages[0]["blocks"]

    assert count == 1
    print("[OK] Titre fragmente reconstruit")

    assert blocks[0]["text"] == (
        "5.5 L'architecture d'un cluster"
    )
    print("[OK] Numero et titre reunis")

    assert blocks[0]["type"] == "heading"
    print("[OK] Type heading conserve")

    assert len(blocks[0]["original_blocks"]) == 2
    print("[OK] Tracabilite des blocs conservee")

    assert len(blocks) == 2
    assert blocks[1]["text"] == (
        "Un cluster contient plusieurs noeuds."
    )
    print("[OK] Contenu technique conserve")

    print("\nTous les tests sont passes.")

def test_centered_heading():

    pages = [{
        "page": 28,
        "page_width": 720,
        "page_height": 540,
        "blocks": [
            {
                "text": "5.5",
                "type": "heading",
                "font_size": 32.06,
                "bbox": [
                    352.68, 147.71,
                    397.93, 186.80
                ]
            },
            {
                "text": "L'architecture d'un cluster",
                "type": "heading",
                "font_size": 27.98,
                "bbox": [
                    183.65, 225.08,
                    560.76, 259.19
                ]
            }
        ]
    }]

    count = reconstruct_headings(pages)

    assert count == 1

    assert len(pages[0]["blocks"]) == 1

    assert pages[0]["blocks"][0]["text"] == (
        "5.5 L'architecture d'un cluster"
    )

    print("[OK] Reconstruction des titres centres")


if __name__ == "__main__":
    run_tests()
    test_centered_heading()