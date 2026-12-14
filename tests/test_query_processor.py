
import sys

from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parents[1]

sys.path.insert(0, str(ROOT_DIR))

from rag.query_processor import normalize_query


def test_arabic_normalization():

    question = (
        "ما الفرق بين البود والحاوية في كوبيرنيتس؟"
    )

    result = normalize_query(question)

    expected = (
        "ما الفرق بين Pod و Container في Kubernetes؟"
    )

    print("Original:", question)
    print("Normalized:", result)

    assert result == expected, (
        f"Unexpected normalization: {result}"
    )

    print("TEST PASSED: Arabic normalization")


def test_french_preserved():

    question = (
        "Quelle est la difference entre Docker et Kubernetes ?"
    )

    assert normalize_query(question) == question

    print("TEST PASSED: French preserved")


def test_english_preserved():

    question = "What is a Kubernetes Pod?"

    assert normalize_query(question) == question

    print("TEST PASSED: English preserved")


def test_mixed_query():

    question = "ما الفرق بين Pod و Container في Kubernetes؟"

    assert normalize_query(question) == question

    print("TEST PASSED: mixed query preserved")


def test_invalid_question():

    for question in ["", "   ", None]:

        try:
            normalize_query(question)

        except ValueError:
            continue

        raise AssertionError(
            "Expected ValueError"
        )

    print("TEST PASSED: invalid question")


def test_idempotence():

    question = "اشرح البود والحاويات في كوبيرنيتس"

    first = normalize_query(question)

    second = normalize_query(first)

    assert first == second

    print("TEST PASSED: normalization idempotence")


if __name__ == "__main__":

    test_arabic_normalization()
    test_french_preserved()
    test_english_preserved()
    test_mixed_query()
    test_invalid_question()
    test_idempotence()

    print("\nALL QUERY PROCESSOR TESTS PASSED")
