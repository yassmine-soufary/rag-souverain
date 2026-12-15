"""Sélection seule et intégration au parcours autorisé."""

from copy import deepcopy
from unittest.mock import Mock, patch

import pytest

from rag import config
from rag.context_selector import select_context_chunks
from rag.document_service import DocumentConsistencyError, DocumentService
from rag.schemas import RAGQueryRequest


def passage(name, score, text):
    return {
        "document_id": name,
        "chunk_id": name + "-1",
        "filename": name + ".txt",
        "score": score,
        "text": text,
        "page": 3,
        "pages": [3, 4],
        "page_start": 3,
        "page_end": 4,
        "section": "Essai",
    }


@pytest.fixture
def candidates():
    return [
        passage("a", 0.91, "Le trajet dure dix minutes."),
        passage("b", 0.82, "The price is eight euros."),
        passage("c", 0.75, "الانطلاق صباحا"),
    ]


def test_simple_question(candidates):
    assert select_context_chunks("Quelle durée ?", candidates) == candidates[:1]


@pytest.mark.parametrize("question", [
    "Compare les trois offres.",
    "How do these options differ?",
    "ما الفرق بين الخيارات؟",
])
def test_complementary_evidence(question, candidates):
    assert select_context_chunks(question, candidates) == candidates


def test_repeated_text(candidates):
    candidates[1]["text"] = "  Le trajet   dure dix minutes. "
    assert select_context_chunks("Compare", candidates) == candidates[::2]


def test_negation_preserved(candidates):
    candidates[1]["text"] = "Le trajet ne dure pas dix minutes."
    assert select_context_chunks("Compare", candidates) == candidates


def test_close_scores(candidates):
    candidates[1]["score"] = 0.909
    assert select_context_chunks("Durée ?", candidates) == candidates[:2]


def test_weak_scores(candidates):
    for chunk, score in zip(candidates, [-0.2, -0.25, -0.4]):
        chunk["score"] = score
    assert select_context_chunks("Prix ?", candidates) == candidates[:1]


def test_empty_context():
    assert select_context_chunks("Prix ?", []) == []


def test_metadata_unchanged(candidates):
    original = deepcopy(candidates)
    result = select_context_chunks("Compare", candidates)
    assert candidates == original
    assert all(a is b for a, b in zip(result, candidates, strict=True))


def test_only_input_passages(candidates):
    assert select_context_chunks("Compare a, b, c", candidates[1:]) == candidates[1:]


@pytest.fixture
def secured(monkeypatch, candidates):
    from qdrant_client import QdrantClient

    client = QdrantClient(":memory:")
    with patch("qdrant_client.QdrantClient", return_value=client):
        from rag import pipeline, retriever

    monkeypatch.setattr(config, "RELIABLE_GENERATION_V3", False)
    monkeypatch.setattr(config, "MULTILINGUAL_GENERATION_V2", False)
    monkeypatch.setattr(config, "ADAPTIVE_CONTEXT", True)
    service = Mock(spec=DocumentService)
    service.prepare_search_scope.return_value = {
        c["document_id"]: {"payloads": {c["chunk_id"]: c}}
        for c in candidates
    }
    service.verify_search_scope.return_value = True
    generate = Mock(return_value="Dix minutes.")
    monkeypatch.setattr(pipeline, "generate_response", generate)
    monkeypatch.setattr(retriever, "retrieve_verified_chunks", Mock(return_value=candidates))

    def ask():
        request = RAGQueryRequest(question="Quelle durée ?", document_ids=["a", "b", "c"])
        return pipeline.query_authorized_rag(request, service)

    yield pipeline, service, generate, ask
    client.close()


def test_disabled_identical_v0(secured, candidates, monkeypatch):
    pipeline, _, generate, ask = secured
    monkeypatch.setattr(config, "ADAPTIVE_CONTEXT", False)
    with patch("rag.context_selector.select_context_chunks", side_effect=AssertionError):
        result = ask()
    context, _ = pipeline.build_context(candidates)
    generate.assert_called_once_with(pipeline.build_prompt("Quelle durée ?", context))
    assert result.sources == pipeline.build_verified_sources(candidates)


def test_sources_and_scope(secured, candidates):
    pipeline, service, generate, ask = secured
    result = ask()
    assert result.sources == pipeline.build_verified_sources(candidates[:1])
    assert set(service.verify_search_scope.call_args.args[0]) == {"a"}
    context, _ = pipeline.build_context(candidates[:1])
    generate.assert_called_once_with(pipeline.build_prompt("Quelle durée ?", context))


def test_budget_fallback(secured, candidates):
    pipeline, _, generate, ask = secured
    candidates[0]["text"] = "Z" * 10000
    result = ask()
    assert result.sources == pipeline.build_verified_sources(candidates[1:])
    assert "ZZZZ" not in generate.call_args.args[0]


def test_reject_injected_document(secured):
    _, _, generate, ask = secured
    with patch("rag.context_selector.select_context_chunks",
               return_value=[passage("foreign", 1.0, "private")]):
        with pytest.raises(DocumentConsistencyError):
            ask()
    generate.assert_not_called()


def test_final_check(secured):
    pipeline, service, _, ask = secured
    service.verify_search_scope.return_value = False
    result = ask()
    assert not result.sources
    assert result.answer == pipeline.NO_INFORMATION_MESSAGES["fr"]