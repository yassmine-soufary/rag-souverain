import httpx
import pytest

from fastapi import HTTPException

from app.services import rag_client


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(autouse=True)
def internal_token(monkeypatch):
    monkeypatch.setenv(
        "RAG_INTERNAL_TOKEN",
        "test-rag-token"
    )


def mock_transport(monkeypatch, handler):

    original_client = httpx.AsyncClient

    def fake_client(*args, **kwargs):

        kwargs["transport"] = httpx.MockTransport(
            handler
        )

        return original_client(*args, **kwargs)

    monkeypatch.setattr(
        rag_client.httpx,
        "AsyncClient",
        fake_client
    )


@pytest.mark.anyio
async def test_successful_rag_response(monkeypatch):

    def handler(request):

        assert request.url.path == "/rag/query"

        assert request.headers["Authorization"] == (
            "Bearer test-rag-token"
        )

        return httpx.Response(
            200,
            json={
                "success": True,
                "answer": "Reponse de test",
                "sources": [
                    {
                        "document_id": "doc1",
                        "filename": "cours.pdf",
                        "chunk_id": "chunk1",
                        "page": 1,
                        "score": 0.85
                    }
                ]
            }
        )

    mock_transport(monkeypatch, handler)

    result = await rag_client.query_rag(
        "Question de test",
        ["doc1"]
    )

    assert result["success"] is True
    assert result["answer"] == "Reponse de test"
    assert result["sources"][0]["document_id"] == "doc1"


@pytest.mark.anyio
async def test_unauthorized_source(monkeypatch):

    def handler(request):

        return httpx.Response(
            200,
            json={
                "success": True,
                "answer": "Confidential",
                "sources": [
                    {
                        "document_id": "private-doc",
                        "filename": "private.pdf"
                    }
                ]
            }
        )

    mock_transport(monkeypatch, handler)

    with pytest.raises(HTTPException) as error:

        await rag_client.query_rag(
            "Question",
            ["doc1"]
        )

    assert error.value.status_code == 502


@pytest.mark.anyio
async def test_rag_timeout(monkeypatch):

    def handler(request):

        raise httpx.ReadTimeout(
            "Timeout",
            request=request
        )

    mock_transport(monkeypatch, handler)

    with pytest.raises(HTTPException) as error:

        await rag_client.query_rag(
            "Question",
            ["doc1"]
        )

    assert error.value.status_code == 504


@pytest.mark.anyio
async def test_rag_unavailable(monkeypatch):

    def handler(request):

        raise httpx.ConnectError(
            "Connection refused",
            request=request
        )

    mock_transport(monkeypatch, handler)

    with pytest.raises(HTTPException) as error:

        await rag_client.query_rag(
            "Question",
            ["doc1"]
        )

    assert error.value.status_code == 503


@pytest.mark.anyio
async def test_internal_authentication_failure(monkeypatch):

    def handler(request):

        return httpx.Response(
            401,
            json={"detail": "Unauthorized"}
        )

    mock_transport(monkeypatch, handler)

    with pytest.raises(HTTPException) as error:

        await rag_client.query_rag(
            "Question",
            ["doc1"]
        )

    assert error.value.status_code == 503


@pytest.mark.anyio
async def test_invalid_rag_response(monkeypatch):

    def handler(request):

        return httpx.Response(
            200,
            json={"unexpected": "response"}
        )

    mock_transport(monkeypatch, handler)

    with pytest.raises(HTTPException) as error:

        await rag_client.query_rag(
            "Question",
            ["doc1"]
        )

    assert error.value.status_code == 502


@pytest.mark.anyio
async def test_missing_internal_token(monkeypatch):

    monkeypatch.delenv(
        "RAG_INTERNAL_TOKEN",
        raising=False
    )

    with pytest.raises(HTTPException) as error:

        await rag_client.query_rag(
            "Question",
            ["doc1"]
        )

    assert error.value.status_code == 503


@pytest.mark.anyio
async def test_empty_document_scope():

    result = await rag_client.query_rag(
        "Question",
        []
    )

    assert result["success"] is True
    assert result["sources"] == []


@pytest.mark.anyio
@pytest.mark.parametrize("status", [400, 409, 413, 422])
async def test_upstream_contract_errors(monkeypatch, status):
    def handler(request):
        return httpx.Response(status, json={"detail": [{"msg": "internal detail"}]})
    mock_transport(monkeypatch, handler)
    with pytest.raises(HTTPException) as error:
        await rag_client.query_rag("Question", ["doc1"])
    assert error.value.status_code == status
    assert "internal detail" not in str(error.value.detail)


@pytest.mark.anyio
@pytest.mark.parametrize("question,ids,status", [
    ("x" * 4001, ["doc1"], 422),
    ("Question", [str(i) for i in range(1001)], 413),
])
async def test_contract_limits(monkeypatch, question, ids, status):
    def handler(request):
        pytest.fail("Oversized request must not reach RAG")
    mock_transport(monkeypatch, handler)
    with pytest.raises(HTTPException) as error:
        await rag_client.query_rag(question, ids)
    assert error.value.status_code == status
