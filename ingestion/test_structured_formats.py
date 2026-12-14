
from pathlib import Path
from tempfile import TemporaryDirectory

from docx import Document

from extractors.docx_extractor import extract_docx
from extractors.txt_extractor import extract_txt


def test_docx():

    with TemporaryDirectory() as directory:

        path = Path(directory) / "test.docx"

        document = Document()

        document.add_heading("Introduction a Docker", level=1)

        document.add_paragraph(
            "Docker permet de creer des conteneurs."
        )

        document.add_paragraph(
            "Isolation des applications",
            style="List Bullet"
        )

        table = document.add_table(rows=2, cols=2)

        table.cell(0, 0).text = "Commande"
        table.cell(0, 1).text = "Fonction"
        table.cell(1, 0).text = "docker ps"
        table.cell(1, 1).text = "Lister les conteneurs"

        document.add_paragraph("Fin de la section.")

        document.save(path)

        result = extract_docx(path)[0]

        blocks = result["blocks"]
        types = [block["type"] for block in blocks]

        assert types == [
            "heading",
            "paragraph",
            "list_item",
            "table",
            "paragraph"
        ]

        assert all(
            block["section"] == "Introduction a Docker"
            for block in blocks
        )

        assert blocks[3]["rows"][1][0] == "docker ps"
        assert result["page"] is None

        print("[OK] DOCX : titres, listes, tableaux et ordre")


def test_txt():

    with TemporaryDirectory() as directory:

        path = Path(directory) / "test.txt"

        path.write_text(
            "# Introduction a Kubernetes\n\n"
            "Kubernetes orchestre les conteneurs.\n\n"
            "- Scalabilite\n"
            "- Haute disponibilite\n\n"
            "2.1 Architecture\n\n"
            "Un cluster contient plusieurs noeuds.",
            encoding="utf-8"
        )

        result = extract_txt(path)[0]

        blocks = result["blocks"]
        types = [block["type"] for block in blocks]

        assert types == [
            "heading",
            "paragraph",
            "list_item",
            "list_item",
            "heading",
            "paragraph"
        ]

        assert blocks[1]["section"] == "Introduction a Kubernetes"
        assert blocks[-1]["section"] == "2.1 Architecture"
        assert result["page"] is None

        print("[OK] TXT : titres, paragraphes, listes et sections")


if __name__ == "__main__":

    print("\n===== TESTS EXTRACTION STRUCTUREE =====")

    test_docx()
    test_txt()

    print("\nTous les tests sont passes.")
