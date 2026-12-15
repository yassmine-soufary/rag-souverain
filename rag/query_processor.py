
import re
import unicodedata


ARABIC_TECH_TERMS = {
    "كوبيرنيتس": "Kubernetes",
    "كوبرنيتس": "Kubernetes",
    "كوبيرنيتيس": "Kubernetes",
    "كوبرنيتيس": "Kubernetes",

    "دوكر": "Docker",
    "الدوكر": "Docker",

    "البود": "Pod",
    "بود": "Pod",
    "البودات": "Pods",
    "بودات": "Pods",

    "الحاوية": "Container",
    "حاوية": "Container",
    "الحاويات": "Containers",
    "حاويات": "Containers",

    "العنقود": "Cluster",
    "العناقيد": "Clusters",

    "مينيو": "MinIO",
    "كيو درانت": "Qdrant",
    "كودرنت": "Qdrant",

    "أولاما": "Ollama",
    "اولاما": "Ollama"
}


ARABIC_PATTERN = re.compile(
    r"[\u0600-\u06FF]"
)


TECH_TERMS_PATTERN = re.compile(
    r"(?<!\w)(?P<prefix>و|ف)?(?P<term>"
    + "|".join(
        re.escape(term)
        for term in sorted(
            ARABIC_TECH_TERMS,
            key=len,
            reverse=True
        )
    )
    + r")(?!\w)"
)


def replace_technical_term(match):
    """
    Replace technical terms while preserving
    attached Arabic conjunctions.
    """

    prefix = match.group("prefix") or ""
    term = match.group("term")

    replacement = ARABIC_TECH_TERMS[term]

    if prefix:
        return f"{prefix} {replacement}"

    return replacement


def normalize_query(question):
    """
    Normalize Arabic technical terminology
    before semantic retrieval.
    """

    if not isinstance(question, str):
        raise ValueError(
            "Question must be a string"
        )

    question = question.strip()

    if not question:
        raise ValueError(
            "Question must not be empty"
        )

    # Preserve non-Arabic questions
    if not ARABIC_PATTERN.search(question):
        return question

    # Unicode normalization
    normalized = unicodedata.normalize(
        "NFC",
        question
    )

    # Remove Arabic diacritics and tatweel
    normalized = re.sub(
        r"[\u064B-\u065F\u0670\u0640]",
        "",
        normalized
    )

    # Replace technical terms
    normalized = TECH_TERMS_PATTERN.sub(
        replace_technical_term,
        normalized
    )

    # Normalize whitespace
    normalized = " ".join(
        normalized.split()
    )

    return normalized
