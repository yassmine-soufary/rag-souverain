
import logging

from fastapi import (
    APIRouter,
    Depends,
    HTTPException
)

from starlette.concurrency import run_in_threadpool

from minio.error import MinioException
from urllib3.exceptions import HTTPError

from app.schemas import QueryRequest, QueryResponse

from app.security import get_current_user

from app.services.minio_client import (
    list_user_documents
)

from app.services.rag_client import (
    query_rag,
    check_rag_health
)


router = APIRouter(tags=["RAG"])

logger = logging.getLogger(__name__)


@router.post(
    "/query",
    response_model=QueryResponse
)
async def ask_question(
    request: QueryRequest,
    username: str = Depends(get_current_user)
):

    question = request.question.strip()

    if not question:

        raise HTTPException(
            status_code=400,
            detail="La question ne peut pas etre vide"
        )

    # Recuperer les documents autorises
    try:

        documents = await run_in_threadpool(
            list_user_documents,
            username
        )

    except (MinioException, HTTPError):

        logger.exception(
            "Erreur de lecture des documents MinIO"
        )

        raise HTTPException(
            status_code=503,
            detail="Service de stockage indisponible"
        )

    # Calcul des permissions cote serveur
    document_ids = [
        doc["document_id"]
        for doc in documents
    ]

    # Abstention si aucun document autorise
    if not document_ids:

        return {
            "success": True,
            "question": question,
            "answer": (
                "Vous ne disposez d'aucun document "
                "autorise. Veuillez importer un document."
            ),
            "sources": []
        }

    # Communication avec le moteur RAG
    result = await query_rag(
        question=question,
        document_ids=document_ids
    )

    return {
        "success": result["success"],
        "question": question,
        "answer": result["answer"],
        "sources": result["sources"]
    }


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
