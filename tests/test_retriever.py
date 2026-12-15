
import os
import sys
import json
import math

from pathlib import Path
from unittest.mock import patch


ROOT_DIR = Path(__file__).resolve().parents[1]

sys.path.insert(0, str(ROOT_DIR))

# Read-only tests against the indexed corpus
# Collection isolation is managed by pytest fixtures.

from rag.config import COLLECTION_NAME, MAX_TOP_K
from rag.retriever import retrieve_chunks
from rag.document_service import VectorStoreError


KUBERNETES_ID = "5c274bac-335b-5136-b92e-559afa26d51e"

DOCKER_ID = "841719c6-7c82-59cc-89ac-153f11ea34c2"

EXPECTED_POD_CHUNK = "9aa6c743-e91d-53e5-aca6-a4b873d52383"


def load_chunks():

    file_path = (
        ROOT_DIR / "tests" / "fixtures" / "rag_chunks.json"
    )

    with file_path.open("r", encoding="utf-8") as file:
        return json.load(file)


def get_document_ids():

    return list(dict.fromkeys(
        chunk["document_id"]
        for chunk in load_chunks()
    ))


def assert_authorized(results, document_ids):

    authorized_ids = set(document_ids)

    assert all(
        result["document_id"] in authorized_ids
        for result in results
    ), "Unauthorized document returned"


def test_semantic_search():

    results = retrieve_chunks(
        "Quelle est la difference entre un Pod "
        "Kubernetes et un conteneur Docker ?",
        [KUBERNETES_ID],
        top_k=3
    )

    assert len(results) == 3

    assert EXPECTED_POD_CHUNK in {
        result["chunk_id"]
        for result in results
    }

    assert_authorized(results, [KUBERNETES_ID])

    print("TEST PASSED: semantic search")


def test_docker_search():

    results = retrieve_chunks(
        "Comment fonctionne Docker ?",
        [DOCKER_ID],
        top_k=3
    )

    assert results

    assert_authorized(results, [DOCKER_ID])

    print("TEST PASSED: Docker search")


def test_top_k():

    for top_k in [1, 3, 5]:

        results = retrieve_chunks(
            "Explique Kubernetes",
            [KUBERNETES_ID],
            top_k=top_k
        )

        assert len(results) == top_k

    print("TEST PASSED: top_k respected")


def test_score_order():

    results = retrieve_chunks(
        "Explique les pods Kubernetes",
        [KUBERNETES_ID],
        top_k=5
    )

    assert results

    scores = [
        result["score"]
        for result in results
    ]

    assert scores == sorted(
        scores,
        reverse=True
    )

    assert all(
        math.isfinite(score)
        and -1.000001 <= score <= 1.000001
        for score in scores
    )

    print("TEST PASSED: similarity score order")


def test_single_document_permission():

    results = retrieve_chunks(
        "Explique Kubernetes et Docker",
        [DOCKER_ID],
        top_k=5
    )

    assert results

    assert_authorized(results, [DOCKER_ID])

    assert all(
        result["document_id"] != KUBERNETES_ID
        for result in results
    )

    print("TEST PASSED: single document permission")


def test_multiple_document_permissions():

    authorized_ids = [
        KUBERNETES_ID,
        DOCKER_ID
    ]

    results = retrieve_chunks(
        "Explique Kubernetes et Docker",
        authorized_ids,
        top_k=10
    )

    assert results

    assert_authorized(results, authorized_ids)

    print("TEST PASSED: multiple document permissions")


def test_no_authorized_documents():

    with patch(
        "rag.retriever.client.query_points"
    ) as search:

        with patch(
            "rag.retriever.generate_embeddings"
        ) as embeddings:

            results = retrieve_chunks(
                "Explique Kubernetes",
                []
            )

            assert results == []

            search.assert_not_called()
            embeddings.assert_not_called()

    print("TEST PASSED: no authorized documents")


def test_unknown_document():

    results = retrieve_chunks(
        "Explique Kubernetes",
        ["nonexistent-document"]
    )

    assert results == []

    print("TEST PASSED: unknown document")


def test_metadata():

    original_chunks = {
        chunk["chunk_id"]: chunk
        for chunk in load_chunks()
    }

    results = retrieve_chunks(
        "Explique les pods Kubernetes",
        [KUBERNETES_ID],
        top_k=5
    )

    assert results

    fields = [
        "document_id",
        "filename",
        "text",
        "page",
        "pages",
        "page_start",
        "page_end",
        "section",
        "owner_id",
        "collection"
    ]

    for result in results:

        original = original_chunks[
            result["chunk_id"]
        ]

        for field in fields:

            expected = original.get(field)

            if field == "pages":
                expected = expected or []

            assert result[field] == expected, (
                f"Metadata mismatch: {field}"
            )

    print("TEST PASSED: metadata integrity")


def test_multipage_metadata():

    original_chunks = {
        chunk["chunk_id"]: chunk
        for chunk in load_chunks()
        if len(chunk.get("pages") or []) > 1
    }

    assert original_chunks, (
        "No multipage chunks in corpus"
    )

    results = retrieve_chunks(
        "Explique Kubernetes",
        [KUBERNETES_ID],
        top_k=MAX_TOP_K
    )

    multipage_results = [
        result
        for result in results
        if len(result["pages"]) > 1
    ]

    assert multipage_results, (
        "No multipage chunks retrieved"
    )

    for result in multipage_results:

        original = original_chunks[
            result["chunk_id"]
        ]

        assert result["pages"] == original["pages"]

        assert (
            result["page_start"]
            == original["page_start"]
        )

        assert (
            result["page_end"]
            == original["page_end"]
        )

    print("TEST PASSED: multipage metadata")


def test_multilingual_search():

    questions = {
        "French": (
            "Quelle est la difference entre "
            "un pod et un conteneur ?"
        ),
        "English": (
            "What is the difference between "
            "a pod and a container?"
        ),
        "Arabic": (
            "ما الفرق بين البود والحاوية "
            "في كوبيرنيتس؟"
        )
    }

    for language, question in questions.items():

        results = retrieve_chunks(
            question,
            get_document_ids(),
            top_k=5
        )

        assert results

        assert_authorized(
            results,
            get_document_ids()
        )

        print(f"\nLanguage: {language}")

        for result in results:

            print(
                f"Score: {result['score']:.4f} | "
                f"Page: {result['page']} | "
                f"Section: {result['section']}"
            )

        assert EXPECTED_POD_CHUNK in {
            result["chunk_id"]
            for result in results
        }, f"Expected passage missing for {language}"

        print(
            f"TEST PASSED: {language} search"
        )


def test_score_threshold():

    question = (
        "Quelle est la difference entre un Pod "
        "Kubernetes et un conteneur Docker ?"
    )

    baseline = retrieve_chunks(
        question,
        [KUBERNETES_ID],
        top_k=5
    )

    assert baseline

    threshold = baseline[0]["score"] - 0.001

    results = retrieve_chunks(
        question,
        [KUBERNETES_ID],
        top_k=5,
        score_threshold=threshold
    )

    assert results

    assert all(
        result["score"] >= threshold - 0.000001
        for result in results
    )

    print("TEST PASSED: score threshold")


def expect_value_error(function):

    try:

        function()

    except ValueError:

        return

    raise AssertionError(
        "Expected ValueError was not raised"
    )


def test_invalid_inputs():

    expect_value_error(
        lambda: retrieve_chunks(
            "",
            [KUBERNETES_ID]
        )
    )

    expect_value_error(
        lambda: retrieve_chunks(
            "   ",
            [KUBERNETES_ID]
        )
    )

    expect_value_error(
        lambda: retrieve_chunks(
            "Kubernetes",
            None
        )
    )

    expect_value_error(
        lambda: retrieve_chunks(
            "Kubernetes",
            KUBERNETES_ID
        )
    )

    expect_value_error(
        lambda: retrieve_chunks(
            "Kubernetes",
            [""]
        )
    )

    for invalid_top_k in [
        0, -1, True, 1.5, MAX_TOP_K + 1
    ]:

        expect_value_error(
            lambda: retrieve_chunks(
                "Kubernetes",
                [KUBERNETES_ID],
                top_k=invalid_top_k
            )
        )

    for invalid_threshold in [
        -2, 2, True, float("nan")
    ]:

        expect_value_error(
            lambda: retrieve_chunks(
                "Kubernetes",
                [KUBERNETES_ID],
                score_threshold=invalid_threshold
            )
        )

    print("TEST PASSED: invalid input validation")


def test_qdrant_failure():

    with patch(
        "rag.retriever.client.query_points",
        side_effect=ConnectionError(
            "Simulated Qdrant failure"
        )
    ):

        try:

            retrieve_chunks(
                "Explique Kubernetes",
                [KUBERNETES_ID]
            )

        except VectorStoreError as error:
            assert isinstance(error.__cause__, ConnectionError)

            print(
                "TEST PASSED: Qdrant error propagated"
            )

        else:

            raise AssertionError(
                "Qdrant error must be propagated"
            )


if __name__ == "__main__":

    assert COLLECTION_NAME == "documents"

    test_semantic_search()
    test_docker_search()
    test_top_k()
    test_score_order()
    test_single_document_permission()
    test_multiple_document_permissions()
    test_no_authorized_documents()
    test_unknown_document()
    test_metadata()
    test_multipage_metadata()
    test_multilingual_search()
    test_score_threshold()
    test_invalid_inputs()
    test_qdrant_failure()

    print("\nALL RETRIEVER TESTS PASSED")
