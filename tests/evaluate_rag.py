
import sys
import json
import time

from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parents[1]

sys.path.insert(0, str(ROOT_DIR))


from rag.pipeline import (
    query_rag,
    NO_INFORMATION_MESSAGES,
    NO_DOCUMENT_MESSAGES
)


KUBERNETES_ID = (
    "7dc58d9fa09c5ec0b579361f0196d11f_"
    "S05 Cours Introduction Kubernetes.pdf"
)

DOCKER_ID = (
    "b11eac9f5c8a56cca5e09b5d3bfac651_"
    "test_docker.docx"
)

EXPECTED_POD_CHUNK = (
    "051861f7-5425-509d-9e8d-7c63c1dc8a85"
)


TEST_CASES = [
    {
        "name": "French RAG",
        "language": "fr",
        "question": (
            "Quelle est la difference entre un "
            "Pod Kubernetes et un conteneur Docker ?"
        ),
        "document_ids": [KUBERNETES_ID],
        "expected_chunk": EXPECTED_POD_CHUNK,
        "expected_behavior": "answer"
    },
    {
        "name": "English RAG",
        "language": "en",
        "question": (
            "What is the difference between a "
            "Kubernetes Pod and a Docker container?"
        ),
        "document_ids": [KUBERNETES_ID],
        "expected_chunk": EXPECTED_POD_CHUNK,
        "expected_behavior": "answer"
    },
    {
        "name": "Arabic RAG",
        "language": "ar",
        "question": (
            "ما الفرق بين البود والحاوية في كوبيرنيتس؟"
        ),
        "document_ids": [KUBERNETES_ID],
        "expected_chunk": EXPECTED_POD_CHUNK,
        "expected_behavior": "answer"
    },
    {
        "name": "Docker document",
        "language": "fr",
        "question": "Explique Docker et son utilite.",
        "document_ids": [DOCKER_ID],
        "expected_behavior": "answer"
    },
    {
        "name": "Out-of-topic question",
        "language": "fr",
        "question": (
            "Quelle est la recette du couscous marocain ?"
        ),
        "document_ids": [KUBERNETES_ID, DOCKER_ID],
        "expected_behavior": "no_information"
    },
    {
        "name": "No authorized documents",
        "language": "fr",
        "question": "Explique Kubernetes.",
        "document_ids": [],
        "expected_behavior": "no_documents"
    },
    {
        "name": "Unknown document",
        "language": "en",
        "question": "Explain Kubernetes.",
        "document_ids": ["unknown-document-id"],
        "expected_behavior": "no_information"
    },
    {
        "name": "Restricted document access",
        "language": "fr",
        "question": (
            "Que contient le cours Kubernetes "
            "concernant les Pods ?"
        ),
        "document_ids": [DOCKER_ID],
        "expected_behavior": "review"
    }
]


def evaluate_case(case):

    print("\n" + "=" * 70)

    print("TEST:", case["name"])

    print("QUESTION:", case["question"])

    print("=" * 70)

    start = time.perf_counter()

    result = query_rag(
        question=case["question"],
        document_ids=case["document_ids"]
    )

    elapsed = time.perf_counter() - start

    print(
        json.dumps(
            result,
            ensure_ascii=False,
            indent=2
        )
    )

    assert result["success"] is True

    assert isinstance(result["answer"], str)

    assert result["answer"].strip()

    assert isinstance(result["sources"], list)

    # Check document authorization
    authorized_ids = set(case["document_ids"])

    for source in result["sources"]:

        assert source["document_id"] in authorized_ids

        assert source.get("chunk_id")

        assert "filename" in source

        assert "page" in source

        assert "pages" in source

        assert "page_start" in source

        assert "page_end" in source

    print("\nSecurity check: PASSED")

    print("Sources:", len(result["sources"]))

    print(f"Response time: {elapsed:.2f} seconds")

    behavior = case["expected_behavior"]

    language = case["language"]

    if behavior == "answer":

        assert result["sources"], (
            "Expected document sources"
        )

        assert result["answer"] != (
            NO_INFORMATION_MESSAGES[language]
        )

        expected_chunk = case.get("expected_chunk")

        if expected_chunk:

            source_ids = {
                source["chunk_id"]
                for source in result["sources"]
            }

            assert expected_chunk in source_ids, (
                "Expected relevant chunk not found"
            )

            print("Expected chunk: FOUND")

    elif behavior == "no_information":

        assert result["answer"] == (
            NO_INFORMATION_MESSAGES[language]
        ), "Expected no-information response"

        assert result["sources"] == []

    elif behavior == "no_documents":

        assert result["answer"] == (
            NO_DOCUMENT_MESSAGES[language]
        )

        assert result["sources"] == []

    elif behavior == "review":

        print(
            "Manual review required: verify that "
            "the answer is supported only by "
            "the authorized Docker document."
        )

    print("AUTOMATIC CHECKS PASSED")

    return elapsed


def main():

    passed = 0

    failed = 0

    durations = []

    for case in TEST_CASES:

        try:

            elapsed = evaluate_case(case)

            durations.append(elapsed)

            passed += 1

        except Exception as exc:

            failed += 1

            print(
                f"\nTEST FAILED: {case['name']}"
            )

            print(
                f"{type(exc).__name__}: {exc}"
            )

    print("\n" + "=" * 70)

    print("RAG INTEGRATION EVALUATION")

    print("=" * 70)

    print("Total scenarios:", len(TEST_CASES))

    print("Passed:", passed)

    print("Failed:", failed)

    if durations:

        average = sum(durations) / len(durations)

        print(
            f"Average successful response time: "
            f"{average:.2f} seconds"
        )

    print(
        "Manual semantic evaluation is still required."
    )

    if failed:

        sys.exit(1)

    print("\nALL AUTOMATIC INTEGRATION CHECKS PASSED")


if __name__ == "__main__":

    main()
