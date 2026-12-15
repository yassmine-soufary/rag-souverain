"""Sélection dans l'ordre du retrieval, sans accès au stockage."""

import re

from rag.config import CONTEXT_SCORE_GAP


_COMPARISON = re.compile(
    r"\b(?:compar\w*|diff[ée]ren\w*|differ\w*|contrast\w*|versus|vs|"
    r"between|entre|respectively|respectivement|قارن|مقارنة|الفرق|بين)\b",
    re.IGNORECASE,
)


def select_context_chunks(
    question,
    chunks,
    *,
    gap=CONTEXT_SCORE_GAP,
    deduplicate=True,
    preserve_complements=True,
):
    """Conserver les preuves proches du meilleur score ou complémentaires.

    Les entrées sont déjà vérifiées et classées par Qdrant. Le constructeur
    de contexte applique ensuite son budget sur les objets d'origine.
    """
    if not chunks:
        return []

    if not 0 <= gap <= 2:
        raise ValueError("Invalid cosine score gap")

    multiple = preserve_complements and _COMPARISON.search(question)
    best = chunks[0]["score"]
    selected = []
    seen = set()

    for chunk in chunks:
        if not multiple and best - chunk["score"] > gap:
            continue

        # Garder les différences de casse, de nombres et de négation.
        key = " ".join(chunk["text"].split())
        if deduplicate and key in seen:
            continue

        selected.append(chunk)
        seen.add(key)

    return selected