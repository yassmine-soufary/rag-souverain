from pathlib import Path


def extract_txt(file_path):
    text = Path(file_path).read_text(encoding="utf-8-sig")

    return [{
        "text": text,
        "source": Path(file_path).name,
        "page": None
    }]
