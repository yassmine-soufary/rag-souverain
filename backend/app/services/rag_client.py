
import os
import logging

from pathlib import Path

import httpx

from dotenv import load_dotenv
from fastapi import HTTPException
from pydantic import ValidationError

from app.schemas import SourceResponse


ROOT = Path(__file__).resolve().parents[3]

load_dotenv(ROOT / ".env", override=False)

logger = logging.getLogger(__name__)


RAG_API_URL = os.getenv(
    "RAG_API_URL",
    "http://localhost:8001"
).rstrip("/")

RAG_TIMEOUT_SECONDS = float(
    os.getenv("RAG_TIMEOUT_SECONDS", "210")
)


def get_internal_headers():

    token = os.getenv("RAG_INTERNAL_TOKEN")

    if not token:
        raise HTTPException(
            status_code=503,
            detail={
                "code": "RAG_CONFIGURATION_ERROR",
                "message": "Configuration RAG manquante"
            }
        )

    return {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json"
    }


def rag_error(status, code, message):

    return HTTPException(
        status_code=status,
        detail={
            "code": code,
            "message": message
        }
    )


async def query_rag(
    question: str,
    document_ids: list[str]
):

    if not question.strip():
        raise rag_error(
            400,
            "INVALID_QUESTION",
            "La question ne peut pas etre vide"
        )

    if len(question) > 4000:
        raise rag_error(422, "INVALID_QUESTION", "Question limitee a 4000 caracteres")

    if len(document_ids) > 1000:
        raise rag_error(413, "DOCUMENT_SCOPE_TOO_LARGE", "Perimetre documentaire limite a 1000 documents")

    if not document_ids:
        return {
            "success": True,
            "answer": "Aucun document autorise.",
            "sources": []
        }

    payload = {
        "question": question,
        "document_ids": document_ids
    }

    try:

        async with httpx.AsyncClient(
            timeout=httpx.Timeout(
                RAG_TIMEOUT_SECONDS,
                connect=5.0
            )
        ) as client:

            response = await client.post(
                f"{RAG_API_URL}/rag/query",
                json=payload,
                headers=get_internal_headers()
            )

            response.raise_for_status()

            result = response.json()

            if (
                not isinstance(result, dict)
                or result.get("success") is not True
                or not isinstance(result.get("answer"), str)
                or not isinstance(result.get("sources"), list)
            ):
                raise rag_error(
                    502,
                    "INVALID_RAG_RESPONSE",
                    "Reponse RAG invalide"
                )

            allowed_ids = set(document_ids)

            sources = []

            for source in result["sources"]:

                validated = SourceResponse.model_validate(
                    source
                )

                if validated.document_id not in allowed_ids:
                    raise rag_error(
                        502,
                        "UNAUTHORIZED_RAG_SOURCE",
                        "Reponse RAG invalide"
                    )

                sources.append(
                    validated.model_dump()
                )

            return {
                "success": True,
                "answer": result["answer"],
                "sources": sources
            }

    except httpx.TimeoutException:

        raise rag_error(
            504,
            "GENERATION_TIMEOUT",
            "Le moteur RAG met trop de temps a repondre"
        )

    except httpx.HTTPStatusError as error:

        status = error.response.status_code

        try:
            body = error.response.json()
            detail = body.get("detail", {})

            if isinstance(detail, dict):
                upstream_code = detail.get("code")
            else:
                upstream_code = None

        except (ValueError, AttributeError):
            upstream_code = None

        logger.warning(
            "Erreur RAG HTTP %s",
            status
        )

        if status == 504:
            raise rag_error(
                504,
                "GENERATION_TIMEOUT",
                "Delai de generation depasse"
            )

        if status in (401, 403):
            raise rag_error(
                503,
                "RAG_AUTHENTICATION_ERROR",
                "Communication RAG indisponible"
            )

        if status in (400, 413, 422):
            messages = {
                400: ("INVALID_RAG_REQUEST", "Requete RAG invalide"),
                413: ("REQUEST_TOO_LARGE", "Requete RAG trop volumineuse"),
                422: ("INVALID_RAG_REQUEST", "Parametres RAG invalides"),
            }
            code, message = messages[status]
            raise rag_error(status, code, message)

        if status == 409:
            raise rag_error(409, "RAG_CONFLICT", "Etat documentaire modifie. Relancez la question.")

        if status == 503:

            messages = {
                "SERVICE_NOT_READY": "Service RAG non pret",
                "QDRANT_UNAVAILABLE":
                    "Base vectorielle indisponible",
                "OLLAMA_UNAVAILABLE":
                    "Service de generation indisponible",
                "EMBEDDING_UNAVAILABLE":
                    "Service embeddings indisponible",
                "REGISTRY_UNAVAILABLE":
                    "Registre documentaire indisponible"
            }

            code = (
                upstream_code
                if isinstance(upstream_code, str)
                and upstream_code in messages
                else "RAG_UNAVAILABLE"
            )

            raise rag_error(
                503,
                code,
                messages.get(
                    code,
                    "Service RAG indisponible"
                )
            )

        raise rag_error(
            502,
            "RAG_UPSTREAM_ERROR",
            "Erreur de communication avec le moteur RAG"
        )

    except httpx.RequestError:

        raise rag_error(
            503,
            "RAG_UNREACHABLE",
            "Impossible de contacter le moteur RAG"
        )

    except (ValueError, ValidationError):

        raise rag_error(
            502,
            "INVALID_RAG_RESPONSE",
            "Format de reponse RAG invalide"
        )


async def check_health_endpoint(endpoint):

    try:

        async with httpx.AsyncClient(
            timeout=5.0
        ) as client:

            response = await client.get(
                f"{RAG_API_URL}{endpoint}",
                headers=get_internal_headers()
            )

            return response.status_code == 200

    except (httpx.HTTPError, HTTPException):

        return False


async def check_rag_health():

    return await check_health_endpoint(
        "/health"
    )


async def check_generation_health():

    return await check_health_endpoint(
        "/health/generation"
    )


async def check_rag_liveness():

    return await check_health_endpoint(
        "/health/live"
    )


async def check_rag_readiness():

    return await check_health_endpoint(
        "/health/ready"
    )
