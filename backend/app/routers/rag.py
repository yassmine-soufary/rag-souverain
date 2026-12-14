import logging
import sqlite3

from fastapi import APIRouter, Depends, HTTPException

from starlette.concurrency import run_in_threadpool

from minio.error import MinioException
from urllib3.exceptions import HTTPError

from app.schemas import QueryRequest, QueryResponse
from app.security import get_current_user

from app.services.minio_client import list_user_documents

from app.services.permissions import (
    filter_authorized_documents
)

from app.services.rag_client import (
    query_rag,
    check_rag_health,
    check_generation_health
)


router = APIRouter(tags=["RAG"])

logger = logging.getLogger(__name__)


async def get_authorized_ids(username):

    try:

        documents = await run_in_threadpool(
            list_user_documents,
            username
        )

        documents = await run_in_threadpool(
            filter_authorized_documents,
            documents
        )

        return {
            document["document_id"]
            for document in documents
        }

    except (MinioException, HTTPError, sqlite3.Error):

        logger.exception("Permission verification failed")

        raise HTTPException(
            status_code=503,
            detail={
                "code": "PERMISSIONS_UNAVAILABLE",
                "message": (
                    "Impossible de verifier les autorisations"
                )
            }
        )


@router.post("/ask", response_model=QueryResponse)
@router.post(
    "/query",
    response_model=QueryResponse
)
async def ask_question(
    request: QueryRequest,
    username: str = Depends(get_current_user)
):

    result, _ = await answer_with_scope(request, username)
    return result


async def answer_with_scope(request: QueryRequest, username: str):
    question = request.question.strip()

    if not question:

        raise HTTPException(
            status_code=400,
            detail="La question ne peut pas etre vide"
        )

    # First permission verification.
    initial_ids = await get_authorized_ids(username)

    if not initial_ids:

        return {
            "success": True,
            "question": question,
            "answer": (
                "Vous ne disposez d'aucun document autorise. "
                "Veuillez importer un document."
            ),
            "sources": []
        }, initial_ids

    if len(initial_ids) > 1000:
        raise HTTPException(
            status_code=413,
            detail={
                "code": "DOCUMENT_SCOPE_TOO_LARGE",
                "message": "Perimetre limite a 1000 documents autorises"
            }
        )

    # Query the RAG engine with server-side permissions.
    result = await query_rag(
        question=question,
        document_ids=sorted(initial_ids)
    )

    # Second permission verification.
    current_ids = await get_authorized_ids(username)

    # Reject the entire answer if access was lost.
    if not initial_ids.issubset(current_ids):

        raise HTTPException(
            status_code=409,
            detail={
                "code": "PERMISSIONS_CHANGED",
                "message": (
                    "Les permissions documentaires ont change. "
                    "Veuillez relancer votre question."
                )
            }
        )

    # Additional source verification.
    for source in result["sources"]:

        if source["document_id"] not in initial_ids:

            raise HTTPException(
                status_code=502,
                detail={
                    "code": "UNAUTHORIZED_SOURCE",
                    "message": "Reponse RAG invalide"
                }
            )

    return {
        "success": True,
        "question": question,
        "answer": result["answer"],
        "sources": result["sources"]
    }, initial_ids


@router.get("/health/rag")
async def rag_health(
    username: str = Depends(get_current_user)
):

    available = await check_rag_health()

    return {
        "status": (
            "ok" if available else "unavailable"
        )
    }


@router.get("/health/rag/generation")
async def generation_health(
    username: str = Depends(get_current_user)
):

    available = await check_generation_health()

    return {
        "status": (
            "ok" if available else "unavailable"
        )
    }
