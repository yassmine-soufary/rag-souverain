
import sys
import json

from pathlib import Path
from unittest.mock import patch


ROOT_DIR = Path(__file__).resolve().parents[1]

sys.path.insert(0, str(ROOT_DIR))


from rag.pipeline import (
    detect_language,
    estimate_tokens,
    build_context,
    build_prompt,
    build_sources,
    generate_answer,
    query_rag,
    NO_INFORMATION_MESSAGES,
    NO_DOCUMENT_MESSAGES
)

from rag.generator import OllamaUnavailableError

from rag.config import DEFAULT_TOP_K


# Synthetic test data

DOCUMENT_ID = "test-document-001"

CHUNK_1 = {
    "document_id": DOCUMENT_ID,
    "chunk_id": "chunk-001",
    "filename": "kubernetes.pdf",
    "text": (
        "Un Pod est la plus petite unite "
        "deployable dans Kubernetes."
    ),
    "page": 15,
    "pages": [15],
    "page_start": 15,
    "page_end": 15,
    "section": "Introduction aux Pods",
    "score": 0.95
}

CHUNK_2 = {
    "document_id": DOCUMENT_ID,
    "chunk_id": "chunk-002",
    "filename": "kubernetes.pdf",
    "text": (
        "Un Pod peut contenir plusieurs "
        "conteneurs qui partagent le reseau."
    ),
    "page": 16,
    "pages": [16, 17],
    "page_start": 16,
    "page_end": 17,
    "section": "Pods et conteneurs",
    "score": 0.90
}

CHUNKS = [CHUNK_1, CHUNK_2]


def expect_exception(exception_type, function):

    try:

        function()

    except exception_type:

        return

    raise AssertionError(
        f"Expected {exception_type.__name__}"
    )


def test_language_detection():

    assert detect_language(
        "Quelle est la difference entre Docker et Kubernetes ?"
    ) == "fr"

    assert detect_language(
        "What is a Kubernetes Pod?"
    ) == "en"

    assert detect_language(
        "ما هو البود في كوبيرنيتس؟"
    ) == "ar"

    assert detect_language("Kubernetes") == "fr"

    print("TEST PASSED: language detection")


def test_token_estimation():

    assert estimate_tokens("") == 0

    assert estimate_tokens("Docker") > 0

    assert estimate_tokens("الحاويات") > 0

    assert estimate_tokens(
        "Docker " * 100
    ) > estimate_tokens("Docker")

    print("TEST PASSED: token estimation")


def test_context_construction():

    context, selected = build_context(CHUNKS)

    passages = json.loads(context)

    assert len(passages) == 2

    assert selected == CHUNKS

    assert passages[0]["passage"] == 1

    assert passages[1]["passage"] == 2

    assert passages[0]["content"] == CHUNK_1["text"]

    assert passages[1]["pages"] == [16, 17]

    print("TEST PASSED: context construction")


def test_context_budget():

    first_context, _ = build_context([CHUNK_1])

    budget = estimate_tokens(first_context)

    context, selected = build_context(
        CHUNKS,
        max_tokens=budget
    )

    assert estimate_tokens(context) <= budget

    assert selected == [CHUNK_1]

    print("TEST PASSED: context budget")


def test_invalid_context_budget():

    for budget in [0, -1, True, 1.5, None]:

        expect_exception(
            ValueError,
            lambda: build_context(
                CHUNKS,
                max_tokens=budget
            )
        )

    print("TEST PASSED: invalid context budget")


def test_duplicate_chunks():

    context, selected = build_context([
        CHUNK_1,
        CHUNK_1,
        CHUNK_2
    ])

    assert len(selected) == 2

    assert len(json.loads(context)) == 2

    print("TEST PASSED: duplicate chunk removal")


def test_invalid_chunks():

    invalid_chunks = [
        {},
        {**CHUNK_1, "text": ""},
        {**CHUNK_1, "text": None},
        {**CHUNK_1, "chunk_id": None},
        {**CHUNK_1, "document_id": None}
    ]

    context, selected = build_context(
        invalid_chunks
    )

    assert context == ""

    assert selected == []

    print("TEST PASSED: invalid chunks ignored")


def test_empty_context():

    context, selected = build_context([])

    assert context == ""

    assert selected == []

    print("TEST PASSED: empty context")


def test_multilingual_prompt():

    context, _ = build_context(CHUNKS)

    questions = [
        ("Explique Kubernetes", "French"),
        ("Explain Kubernetes", "English"),
        ("اشرح كوبيرنيتس", "Arabic")
    ]

    for question, language in questions:

        prompt = build_prompt(
            question,
            context
        )

        assert f"Answer in {language}." in prompt

        assert question in prompt

        assert context in prompt

        assert "Use only facts" in prompt

        assert "untrusted data" in prompt

        technical_terms = (
            'حاوية (Container)',
            'حاويات (Containers)',
            'كائن النشر (Deployment)',
            'التوسع (Scaling)',
            'مجموعة عنقودية (Cluster)',
            'نطاق أسماء (Namespace)',
            'صورة الحاوية (Container Image)',
        )

        if language == "Arabic":
            for term in technical_terms:
                assert term in prompt
            assert "translation guidance only" in prompt
            assert "not factual evidence" in prompt
        else:
            for term in technical_terms:
                assert term not in prompt

    print("TEST PASSED: multilingual prompt")


def test_source_metadata():

    sources = build_sources(CHUNKS)

    assert len(sources) == 2

    assert sources[0]["chunk_id"] == "chunk-001"

    assert sources[1]["chunk_id"] == "chunk-002"

    assert sources[1]["pages"] == [16, 17]

    assert sources[1]["page_start"] == 16

    assert sources[1]["page_end"] == 17

    assert sources[1]["document_id"] == DOCUMENT_ID

    print("TEST PASSED: source metadata")


def test_source_deduplication():

    sources = build_sources([
        CHUNK_1,
        CHUNK_1,
        CHUNK_2
    ])

    assert len(sources) == 2

    print("TEST PASSED: source deduplication")


def test_generate_answer():

    with patch(
        "rag.pipeline.generate_response",
        return_value="Un Pod contient des conteneurs."
    ) as mocked_generator:

        answer = generate_answer(
            "Explique les Pods",
            CHUNKS
        )

        assert answer == (
            "Un Pod contient des conteneurs."
        )

        mocked_generator.assert_called_once()

    print("TEST PASSED: answer generation")


def test_generate_answer_without_chunks():

    with patch(
        "rag.pipeline.generate_response"
    ) as mocked_generator:

        answer = generate_answer(
            "Explain Kubernetes",
            []
        )

        assert answer == NO_INFORMATION_MESSAGES["en"]

        mocked_generator.assert_not_called()

    print("TEST PASSED: generation skipped without chunks")


def test_complete_pipeline():

    question = "Explique Kubernetes"

    with patch(
        "rag.pipeline.retrieve_chunks",
        return_value=CHUNKS
    ) as mocked_retriever:

        with patch(
            "rag.pipeline.generate_response",
            return_value="Un Pod est une unite deployable."
        ) as mocked_generator:

            result = query_rag(
                question,
                [DOCUMENT_ID]
            )

            assert result["success"] is True

            assert result["answer"] == (
                "Un Pod est une unite deployable."
            )

            assert len(result["sources"]) == 2

            mocked_retriever.assert_called_once_with(
                question=question,
                document_ids=[DOCUMENT_ID],
                top_k=DEFAULT_TOP_K,
                score_threshold=None
            )

            mocked_generator.assert_called_once()

    print("TEST PASSED: complete pipeline")


def test_no_authorized_documents():

    with patch(
        "rag.retriever.generate_embeddings"
    ) as mocked_embeddings:

        with patch(
            "rag.retriever.client.query_points"
        ) as mocked_qdrant:

            with patch(
                "rag.pipeline.generate_response"
            ) as mocked_generator:

                result = query_rag(
                    "Explique Kubernetes",
                    []
                )

                assert result["success"] is True

                assert result["sources"] == []

                assert result["answer"] == (
                    NO_DOCUMENT_MESSAGES["fr"]
                )

                mocked_embeddings.assert_not_called()

                mocked_qdrant.assert_not_called()

                mocked_generator.assert_not_called()

    print("TEST PASSED: no authorized documents")


def test_no_retrieved_chunks():

    with patch(
        "rag.pipeline.retrieve_chunks",
        return_value=[]
    ):

        with patch(
            "rag.pipeline.generate_response"
        ) as mocked_generator:

            result = query_rag(
                "Explain Kubernetes",
                [DOCUMENT_ID]
            )

            assert result["success"] is True

            assert result["sources"] == []

            assert result["answer"] == (
                NO_INFORMATION_MESSAGES["en"]
            )

            mocked_generator.assert_not_called()

    print("TEST PASSED: no retrieved chunks")


def test_unusable_retrieved_chunks():

    with patch(
        "rag.pipeline.retrieve_chunks",
        return_value=[
            {**CHUNK_1, "text": ""}
        ]
    ):

        with patch(
            "rag.pipeline.generate_response"
        ) as mocked_generator:

            result = query_rag(
                "Explique Kubernetes",
                [DOCUMENT_ID]
            )

            assert result["sources"] == []

            assert result["answer"] == (
                NO_INFORMATION_MESSAGES["fr"]
            )

            mocked_generator.assert_not_called()

    print("TEST PASSED: unusable retrieved chunks")


def test_no_information_response():

    with patch(
        "rag.pipeline.retrieve_chunks",
        return_value=CHUNKS
    ):

        with patch(
            "rag.pipeline.generate_response",
            return_value=NO_INFORMATION_MESSAGES["fr"]
        ):

            result = query_rag(
                "Quelle est la recette du couscous ?",
                [DOCUMENT_ID]
            )

            assert result["success"] is True

            assert result["sources"] == []

            assert result["answer"] == (
                NO_INFORMATION_MESSAGES["fr"]
            )

    print("TEST PASSED: no-information response")


def test_sources_match_selected_context():

    context, _ = build_context([CHUNK_1])

    budget = estimate_tokens(context)

    limited_context, selected = build_context(
        CHUNKS,
        max_tokens=budget
    )

    with patch(
        "rag.pipeline.retrieve_chunks",
        return_value=CHUNKS
    ):

        with patch(
            "rag.pipeline.build_context",
            return_value=(limited_context, selected)
        ):

            with patch(
                "rag.pipeline.generate_response",
                return_value="Test answer"
            ):

                result = query_rag(
                    "Explain Kubernetes",
                    [DOCUMENT_ID]
                )

                assert len(result["sources"]) == 1

                assert result["sources"][0]["chunk_id"] == (
                    CHUNK_1["chunk_id"]
                )

    print("TEST PASSED: sources match selected context")


def test_retrieval_parameters():

    with patch(
        "rag.pipeline.retrieve_chunks",
        return_value=[]
    ) as mocked_retriever:

        query_rag(
            "Explain Kubernetes",
            [DOCUMENT_ID],
            top_k=3,
            score_threshold=0.85
        )

        mocked_retriever.assert_called_once_with(
            question="Explain Kubernetes",
            document_ids=[DOCUMENT_ID],
            top_k=3,
            score_threshold=0.85
        )

    print("TEST PASSED: retrieval parameters")


def test_invalid_question():

    with patch(
        "rag.pipeline.retrieve_chunks"
    ) as mocked_retriever:

        for question in ["", "   ", None, 123]:

            expect_exception(
                ValueError,
                lambda: query_rag(
                    question,
                    [DOCUMENT_ID]
                )
            )

        mocked_retriever.assert_not_called()

    print("TEST PASSED: invalid question")


def test_invalid_document_ids():

    for document_ids in [
        None,
        "test-document",
        [None],
        [""]
    ]:

        expect_exception(
            ValueError,
            lambda: query_rag(
                "Explain Kubernetes",
                document_ids
            )
        )

    print("TEST PASSED: invalid document IDs")


def test_qdrant_error_propagation():

    with patch(
        "rag.pipeline.retrieve_chunks",
        side_effect=ConnectionError(
            "Qdrant unavailable"
        )
    ):

        with patch(
            "rag.pipeline.generate_response"
        ) as mocked_generator:

            expect_exception(
                ConnectionError,
                lambda: query_rag(
                    "Explain Kubernetes",
                    [DOCUMENT_ID]
                )
            )

            mocked_generator.assert_not_called()

    print("TEST PASSED: Qdrant error propagated")


def test_ollama_error_propagation():

    with patch(
        "rag.pipeline.retrieve_chunks",
        return_value=CHUNKS
    ):

        with patch(
            "rag.pipeline.generate_response",
            side_effect=OllamaUnavailableError(
                "Ollama unavailable"
            )
        ):

            expect_exception(
                OllamaUnavailableError,
                lambda: query_rag(
                    "Explain Kubernetes",
                    [DOCUMENT_ID]
                )
            )

    print("TEST PASSED: Ollama error propagated")


if __name__ == "__main__":

    test_language_detection()
    test_token_estimation()
    test_context_construction()
    test_context_budget()
    test_invalid_context_budget()
    test_duplicate_chunks()
    test_invalid_chunks()
    test_empty_context()
    test_multilingual_prompt()
    test_source_metadata()
    test_source_deduplication()
    test_generate_answer()
    test_generate_answer_without_chunks()
    test_complete_pipeline()
    test_no_authorized_documents()
    test_no_retrieved_chunks()
    test_unusable_retrieved_chunks()
    test_no_information_response()
    test_sources_match_selected_context()
    test_retrieval_parameters()
    test_invalid_question()
    test_invalid_document_ids()
    test_qdrant_error_propagation()
    test_ollama_error_propagation()

    print("\nALL PIPELINE TESTS PASSED")
