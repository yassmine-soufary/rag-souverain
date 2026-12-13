
import sys
import time

from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

import rag.embeddings as embeddings


class FakeVectors:

    def __init__(self, values):
        self.values = values

    def tolist(self):
        return self.values


@pytest.fixture
def fake_model(monkeypatch):

    monkeypatch.setattr(
        embeddings,
        "_model",
        None
    )

    monkeypatch.setattr(
        embeddings,
        "EMBEDDING_LOCAL_ONLY",
        True
    )

    vector = [1.0] + [0.0] * 383

    model = Mock()

    model.get_embedding_dimension.return_value = 384

    model.encode.side_effect = (
        lambda inputs, **kwargs:
        FakeVectors([
            vector.copy()
            for _ in inputs
        ])
    )

    constructor = Mock(return_value=model)

    fake_module = SimpleNamespace(
        SentenceTransformer=constructor
    )

    monkeypatch.setitem(
        sys.modules,
        "sentence_transformers",
        fake_module
    )

    return model, constructor


def test_initial_state(fake_model):

    _, constructor = fake_model

    assert not embeddings.is_model_loaded()

    constructor.assert_not_called()


def test_empty_batch(fake_model):

    _, constructor = fake_model

    assert embeddings.generate_embeddings([]) == []

    assert not embeddings.is_model_loaded()

    constructor.assert_not_called()


def test_lazy_model_loading(fake_model):

    model, constructor = fake_model

    assert embeddings.get_embedding_model() is model

    assert embeddings.is_model_loaded()

    constructor.assert_called_once_with(
        embeddings.EMBEDDING_MODEL,
        local_files_only=True
    )


def test_model_reuse(fake_model):

    _, constructor = fake_model

    first = embeddings.get_embedding_model()
    second = embeddings.get_embedding_model()

    assert first is second

    assert constructor.call_count == 1


def test_passage_prefix(fake_model):

    model, _ = fake_model

    result = embeddings.generate_embeddings(
        ["Kubernetes", "Docker"]
    )

    model.encode.assert_called_once_with(
        ["passage: Kubernetes", "passage: Docker"],
        normalize_embeddings=True
    )

    assert len(result) == 2
    assert len(result[0]) == 384


def test_query_prefix(fake_model):

    model, _ = fake_model

    embeddings.generate_embeddings(
        ["What is Kubernetes?"],
        is_query=True
    )

    model.encode.assert_called_once_with(
        ["query: What is Kubernetes?"],
        normalize_embeddings=True
    )


@pytest.mark.parametrize(
    "texts, is_query",
    [
        ("invalid", False),
        ([123], False),
        ([""], False),
        (["   "], False),
        (["valid"], "true")
    ]
)
def test_invalid_inputs(
    fake_model,
    texts,
    is_query
):

    _, constructor = fake_model

    with pytest.raises(ValueError):

        embeddings.generate_embeddings(
            texts,
            is_query
        )

    constructor.assert_not_called()


def test_invalid_model_dimension(fake_model):

    model, _ = fake_model

    model.get_embedding_dimension.return_value = 768

    with pytest.raises(
        embeddings.EmbeddingModelError
    ):
        embeddings.get_embedding_model()

    assert not embeddings.is_model_loaded()


def test_model_loading_failure(fake_model):

    _, constructor = fake_model

    constructor.side_effect = OSError(
        "Model unavailable"
    )

    with pytest.raises(
        embeddings.EmbeddingModelError
    ):
        embeddings.get_embedding_model()

    assert not embeddings.is_model_loaded()


def test_model_loading_retry(fake_model):

    model, constructor = fake_model

    constructor.side_effect = [
        OSError("Temporary failure"),
        model
    ]

    with pytest.raises(
        embeddings.EmbeddingModelError
    ):
        embeddings.get_embedding_model()

    assert not embeddings.is_model_loaded()

    assert embeddings.get_embedding_model() is model

    assert constructor.call_count == 2


def test_encoding_failure(fake_model):

    model, _ = fake_model

    model.encode.side_effect = RuntimeError(
        "Encoding failed"
    )

    with pytest.raises(
        embeddings.EmbeddingGenerationError
    ):
        embeddings.generate_embeddings(["test"])


@pytest.mark.parametrize(
    "vectors",
    [
        [],
        [[1.0] * 383],
        [[float("nan")] + [0.0] * 383],
        [[float("inf")] + [0.0] * 383],
        [[0.0] * 384],
        [[2.0] + [0.0] * 383]
    ]
)
def test_invalid_vectors(fake_model, vectors):

    model, _ = fake_model

    model.encode.side_effect = None

    model.encode.return_value = FakeVectors(
        vectors
    )

    with pytest.raises(
        embeddings.EmbeddingGenerationError
    ):
        embeddings.generate_embeddings(["test"])


def test_concurrent_model_loading(fake_model):

    model, constructor = fake_model

    def slow_constructor(*args, **kwargs):

        time.sleep(0.05)

        return model

    constructor.side_effect = slow_constructor

    with ThreadPoolExecutor(
        max_workers=8
    ) as executor:

        results = list(
            executor.map(
                lambda _: embeddings.get_embedding_model(),
                range(8)
            )
        )

    assert all(
        result is model
        for result in results
    )

    assert constructor.call_count == 1


def test_legacy_dimension_method(fake_model):

    _, constructor = fake_model

    legacy_model = SimpleNamespace(
        get_sentence_embedding_dimension=lambda: 384
    )

    constructor.return_value = legacy_model

    assert (
        embeddings.get_embedding_model()
        is legacy_model
    )
