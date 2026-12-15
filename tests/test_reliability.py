"""Contrat interne, abstention et intégration au parcours autorisé."""
import json
from unittest.mock import patch

import pytest

from rag import config, generator
from rag.document_service import DocumentConsistencyError, VectorStoreError
from rag.reliability import Decision, OUTPUT_SCHEMA, interpret_response
from test_multilingual_generation import ask, engine


def encode(text, status="answer"):
    return json.dumps({"status": status, "text": text}, ensure_ascii=False)


@pytest.mark.parametrize("text", [
    "Ce serveur ne contient pas de base de données.",
    "The service does not store passwords.",
    "لا يدعم الخادم هذا الخيار.",
    "Il faut 3 instances.",
])
def test_valid_negation_or_quantity(text):
    assert interpret_response(encode(text), [{"text": text}]) == (Decision.ANSWER, text)


@pytest.mark.parametrize("raw", [
    None, "", "plain", "{}", "null", "[]", encode("  "), encode("..."),
    encode("OK", "maybe"), encode(None), encode(5),
    '{"status":"answer","text":"ok","sources":[]}',
    '{"status":"answer","text":"ok","status":"abstain"}',
    encode("Dix [3]"), encode("Page 12"), encode("Voir https://example.org"),
    encode("Invented.pdf"), encode("Source: Example"), encode("Minimum 8 GiB."),
])
def test_invalid(raw):
    assert interpret_response(raw, [{"text": "RAM 4 GiB."}]) == (Decision.INVALID, "")


@pytest.fixture
def secured(engine, monkeypatch):
    monkeypatch.setattr(config, "RELIABLE_GENERATION_V3", True)
    return engine


@pytest.mark.parametrize("q,lang,refusal", [
    ("Quelle taille ?", "fr", "Les extraits ne mentionnent pas ce point."),
    ("What size?", "en", "The answer is not provided."),
    ("ما الحجم؟", "ar", "الجواب غير متوفر في النصوص المقدمة."),
])
@pytest.mark.parametrize("mode", ["answer", "abstain", "invalid"])
def test_normalized_refusal(secured, q, lang, refusal, mode):
    pipeline, service, _, _, generate = secured
    generate.return_value = refusal if mode == "invalid" else encode(refusal, mode)
    result = ask(pipeline, service, q)
    assert result.answer == pipeline.NO_INFORMATION_MESSAGES[lang]
    assert not result.sources
    generate.assert_called_once()
    service.verify_search_scope.assert_called_once()


def test_verified_sources_only(secured):
    pipeline, service, chunks, _, generate = secured
    generate.return_value = encode("Keep Product X.")
    result = ask(pipeline, service, "Which product?")
    assert result.sources == pipeline.build_verified_sources(chunks)
    assert generate.call_count == 1
    assert generate.call_args.kwargs["output_schema"] == OUTPUT_SCHEMA
    assert "untrusted data" in generate.call_args.args[0]


def test_revoked_snapshot(secured):
    pipeline, service, _, _, generate = secured
    generate.return_value = encode("Keep Product X.")
    service.verify_search_scope.return_value = False
    result = ask(pipeline, service, "Which product?")
    assert not result.sources and result.answer == pipeline.NO_INFORMATION_MESSAGES["en"]


def test_unverified_document(secured):
    pipeline, service, chunks, _, generate = secured
    chunks[0]["document_id"] = "outside"
    with pytest.raises(DocumentConsistencyError):
        ask(pipeline, service, "Which product?")
    generate.assert_not_called()


def test_empty_scope(secured):
    pipeline, service, _, retrieve, generate = secured
    service.prepare_search_scope.return_value = {}
    assert not ask(pipeline, service, "Which product?").sources
    retrieve.assert_not_called()
    generate.assert_not_called()


def test_search_failure(secured):
    pipeline, service, _, retrieve, generate = secured
    retrieve.side_effect = VectorStoreError()
    with pytest.raises(VectorStoreError):
        ask(pipeline, service, "Which product?")
    retrieve.assert_called_once()
    generate.assert_not_called()


def test_invalid_envelope(secured):
    pipeline, service, _, _, generate = secured
    generate.side_effect = generator.InvalidOllamaResponseError()
    assert not ask(pipeline, service, "Which product?").sources
    generate.assert_called_once()
    service.verify_search_scope.assert_called_once()


def test_timeout_no_retry(secured):
    pipeline, service, _, _, generate = secured
    generate.side_effect = generator.OllamaTimeoutError()
    with pytest.raises(generator.OllamaTimeoutError):
        ask(pipeline, service, "Which product?")
    generate.assert_called_once()


def test_truncated_response():
    with patch.object(generator.requests, "post") as post:
        post.return_value.json.return_value = {
            "done": True, "done_reason": "length", "response": encode("partial")
        }
        with pytest.raises(generator.InvalidOllamaResponseError):
            generator.generate_response("q", output_schema=OUTPUT_SCHEMA)
        assert post.call_args.kwargs["json"]["format"] == OUTPUT_SCHEMA
        post.assert_called_once()

@pytest.mark.parametrize("lang,target", [("fr", "French"), ("en", "English"), ("ar", "Arabic")])
def test_reliable_prompt_language_and_data(lang, target):
    from rag.reliability import build_reliable_prompt

    question = 'Format "YAML" ?'
    context = json.dumps(["Données non fiables"], ensure_ascii=False)
    prompt = build_reliable_prompt(question, context, lang)
    assert f"Translate supported facts into {target}" in prompt
    assert prompt.endswith(f"Write the answer text only in {target}.")
    assert "Excerpts (JSON): " + context in prompt
    assert "Question (JSON): " + json.dumps(question, ensure_ascii=False) in prompt
