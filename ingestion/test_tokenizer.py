
from tokenizer_utils import (
    get_tokenizer,
    count_tokens,
    count_passage_tokens,
    fits_chunk_budget,
    fits_model_limit
)

from config import EMBEDDING_MODEL


def run_tests():

    tokenizer = get_tokenizer()

    print("\n===== TOKENIZER E5 =====")

    print("Modele :", EMBEDDING_MODEL)
    print("Tokenizer :", type(tokenizer).__name__)
    print("Limite annoncee :", tokenizer.model_max_length)

    examples = {
        "Francais": (
            "Kubernetes permet d'orchestrer "
            "les applications conteneurisees."
        ),

        "Anglais": (
            "Kubernetes manages containerized "
            "applications."
        ),

        "Arabe": (
            "يسمح كوبيرنيتيس بإدارة التطبيقات "
            "داخل الحاويات."
        ),

        "Code": (
            "kubectl run nginx-pod "
            "--image=nginx --dry-run=client"
        )
    }

    for language, text in examples.items():

        tokens = count_tokens(text)
        passage_tokens = count_passage_tokens(text)

        print(f"\nLangue : {language}")
        print("Texte :", text)
        print("Caracteres :", len(text))
        print("Tokens du texte :", tokens)
        print("Tokens avec prefixe :", passage_tokens)

        assert tokens > 0
        assert passage_tokens > tokens
        assert fits_chunk_budget(text)
        assert fits_model_limit(text)

    print("\n[OK] Tokenisation multilingue")

    long_text = (
        "Kubernetes orchestre les conteneurs. "
        * 1000
    )

    assert not fits_chunk_budget(long_text)
    assert not fits_model_limit(long_text)

    print("[OK] Detection des textes trop longs")

    assert get_tokenizer() is get_tokenizer()

    print("[OK] Tokenizer charge une seule fois")

    print("\nTous les tests sont passes.")


if __name__ == "__main__":
    run_tests()
