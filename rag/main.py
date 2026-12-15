"""REST API entrypoint for the sovereign RAG engine."""

from contextlib import asynccontextmanager
from secrets import compare_digest
from typing import Annotated
import logging

from fastapi import (
    Depends,
    FastAPI,
    HTTPException,
    Path,
    Query,
    status,
)

from fastapi.security import (
    HTTPAuthorizationCredentials,
    HTTPBearer,
)

from rag.config import (
    RAG_BACKEND_TOKEN,
    RAG_INGESTION_TOKEN,
    validate_api_security,
)

from rag.registry import (
    DocumentRegistry,
    RegistryError,
    RevisionError,
    MAX_SQLITE_INTEGER,
)

from rag.document_service import (
    DocumentService,
    DocumentConsistencyError,
    VectorStoreError,
)

from rag.schemas import (
    DocumentIndexRequest,
    DocumentIndexResponse,
    DocumentDeleteResponse,
    DocumentInventoryResponse,
    RAGQueryRequest,
    RAGQueryResponse,
    HealthResponse,
    GenerationHealthResponse,
    ErrorResponse,
)


from rag.logging_config import configure_logging

configure_logging()

logger = logging.getLogger(__name__)


# ==================================================
# Application lifecycle
# ==================================================

@asynccontextmanager
async def lifespan(app: FastAPI):

    import asyncio

    validate_api_security()

    app.state.document_service = None

    def initialize_dependencies():

        from rag import indexer
        from rag.embeddings import get_embedding_model

        registry = DocumentRegistry()

        registry.initialize()

        indexer.create_collection()

        get_embedding_model()

        return DocumentService(registry)

    async def initialize_with_retry():

        while True:

            try:

                service = await asyncio.to_thread(
                    initialize_dependencies
                )

                app.state.document_service = service

                logger.info(
                    "RAG document service initialized"
                )

                return

            except asyncio.CancelledError:

                raise

            except Exception:

                logger.warning(
                    "RAG initialization unavailable; retrying"
                )

                await asyncio.sleep(5)

    initialization_task = asyncio.create_task(
        initialize_with_retry()
    )

    try:

        yield

    finally:

        initialization_task.cancel()

        try:

            await initialization_task

        except asyncio.CancelledError:

            pass

        app.state.document_service = None



# ==================================================
# FastAPI application
# ==================================================

app = FastAPI(
    title="RAG Souverain - RAG Engine",
    description=(
        "Internal REST API for multilingual document "
        "indexing, authorized retrieval and local "
        "language model generation."
    ),
    version="0.1.0",
    lifespan=lifespan,
    openapi_tags=[
        {
            "name": "Health",
            "description": "Service health and readiness",
        },
        {
            "name": "Documents",
            "description": "Internal document synchronization",
        },
        {
            "name": "RAG",
            "description": "Authorized document retrieval",
        },
    ],
    responses={
        400: {
            "model": ErrorResponse,
            "description": "Invalid request content length",
        },
        413: {
            "model": ErrorResponse,
            "description": "Request body too large",
        },
        500: {
            "model": ErrorResponse,
            "description": "Internal application error",
        },
    },
)


from rag.middleware import RequestBodyLimitMiddleware

app.add_middleware(RequestBodyLimitMiddleware)

from rag.middleware import UnexpectedErrorMiddleware

app.add_middleware(UnexpectedErrorMiddleware)



# ==================================================
# Structured API errors
# ==================================================

def api_error(
    status_code: int,
    code: str,
    message: str,
    headers: dict[str, str] | None = None,
):

    return HTTPException(
        status_code=status_code,
        detail={
            "code": code,
            "message": message,
        },
        headers=headers,
    )


def service_not_ready():

    return api_error(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        code="SERVICE_NOT_READY",
        message="The RAG service is not ready.",
    )


# ==================================================
# Document service operations
# ==================================================

def execute_document_operation(
    operation_name: str,
    *args,
):

    service = getattr(
        app.state,
        "document_service",
        None,
    )

    if service is None:
        raise service_not_ready()

    try:

        operation = getattr(
            service,
            operation_name,
        )

        return operation(*args)

    except RevisionError as exc:

        raise HTTPException(
            status_code=409,
            detail={
                "code": exc.code,
                "message": str(exc),
                "document_id": exc.document_id,
                "received_revision": exc.received_revision,
                "current_revision": exc.current_revision,
            },
        ) from exc

    except VectorStoreError as exc:

        logger.warning(
            "Vector store operation failed: %s",
            operation_name,
        )

        raise api_error(
            status_code=503,
            code="QDRANT_UNAVAILABLE",
            message=(
                "The vector operation could not "
                "be completed."
            ),
        ) from exc

    except (
        RegistryError,
        DocumentConsistencyError,
    ) as exc:

        logger.warning(
            "Document synchronization unavailable: %s",
            operation_name,
        )

        raise api_error(
            status_code=503,
            code="SERVICE_NOT_READY",
            message=(
                "Document synchronization "
                "is unavailable."
            ),
        ) from exc

    except ValueError as exc:

        raise api_error(
            status_code=422,
            code="INVALID_DOCUMENT_REQUEST",
            message=(
                "Invalid document synchronization "
                "request."
            ),
        ) from exc

    except Exception as exc:

        logger.error(
            "Unexpected document operation failure: %s",
            operation_name,
        )

        raise api_error(
            status_code=500,
            code="INTERNAL_ERROR",
            message=(
                "An internal document operation failed."
            ),
        ) from exc


# ==================================================
# Internal authentication
# ==================================================

bearer_scheme = HTTPBearer(
    auto_error=False,
    scheme_name="InternalBearerToken",
    description="Internal service authentication token",
)


def tokens_match(
    received: str,
    expected: str,
) -> bool:

    if not expected:
        return False

    return compare_digest(
        received.encode("utf-8"),
        expected.encode("utf-8"),
    )


def get_internal_role(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Depends(bearer_scheme),
    ],
) -> str:

    if credentials is None:

        raise api_error(
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="INVALID_INTERNAL_TOKEN",
            message="Invalid or missing internal token.",
            headers={
                "WWW-Authenticate": "Bearer",
            },
        )

    token = credentials.credentials

    if tokens_match(token, RAG_BACKEND_TOKEN):
        return "backend"

    if tokens_match(token, RAG_INGESTION_TOKEN):
        return "ingestion"

    raise api_error(
        status_code=status.HTTP_401_UNAUTHORIZED,
        code="INVALID_INTERNAL_TOKEN",
        message="Invalid or missing internal token.",
        headers={
            "WWW-Authenticate": "Bearer",
        },
    )


def require_backend(
    role: Annotated[
        str,
        Depends(get_internal_role),
    ],
) -> str:

    if role != "backend":

        raise api_error(
            status_code=status.HTTP_403_FORBIDDEN,
            code="FORBIDDEN_OPERATION",
            message=(
                "This operation requires the backend role."
            ),
        )

    return role


def require_ingestion(
    role: Annotated[
        str,
        Depends(get_internal_role),
    ],
) -> str:

    if role != "ingestion":

        raise api_error(
            status_code=status.HTTP_403_FORBIDDEN,
            code="FORBIDDEN_OPERATION",
            message=(
                "This operation requires the ingestion role."
            ),
        )

    return role


BackendRole = Annotated[
    str,
    Depends(require_backend),
]

IngestionRole = Annotated[
    str,
    Depends(require_ingestion),
]

InternalRole = Annotated[
    str,
    Depends(get_internal_role),
]


# ==================================================
# Common OpenAPI response descriptions
# ==================================================

AUTH_ERRORS = {
    401: {
        "model": ErrorResponse,
        "description": "Invalid or missing internal token",
    },
    403: {
        "model": ErrorResponse,
        "description": "Forbidden operation",
    },
}

NOT_READY_ERROR = {
    503: {
        "model": ErrorResponse,
        "description": "Service not ready",
    },
}

PROTECTED_RESPONSES = {
    **AUTH_ERRORS,
    **NOT_READY_ERROR,
}

DOCUMENT_READ_RESPONSES = {
    **PROTECTED_RESPONSES,
    500: {
        "model": ErrorResponse,
        "description": "Internal error",
    },
}

DOCUMENT_WRITE_RESPONSES = {
    **DOCUMENT_READ_RESPONSES,
    409: {
        "model": ErrorResponse,
        "description": "Revision conflict",
    },
}


# ==================================================
# Health endpoints
# ==================================================

@app.get(
    "/health/live",
    response_model=HealthResponse,
    tags=["Health"],
)
def health_live():

    from rag.health import check_liveness

    check_liveness()

    return HealthResponse()


@app.get(
    "/health/ready",
    response_model=HealthResponse,
    responses=NOT_READY_ERROR,
    tags=["Health"],
)
def health_ready():

    from rag.health import (
        check_readiness,
        ReadinessError,
    )

    service = getattr(
        app.state,
        "document_service",
        None,
    )

    try:

        check_readiness(service)

    except ReadinessError as exc:

        raise service_not_ready() from exc

    return HealthResponse()


@app.get(
    "/health",
    response_model=HealthResponse,
    responses=PROTECTED_RESPONSES,
    tags=["Health"],
)
def health(role: InternalRole):

    return health_ready()


@app.get(
    "/health/generation",
    response_model=GenerationHealthResponse,
    responses=PROTECTED_RESPONSES,
    tags=["Health"],
)
def health_generation(role: BackendRole):

    from rag.config import LLM_MODEL

    from rag.health import (
        check_generation_readiness,
        GenerationReadinessError,
    )

    try:

        check_generation_readiness()

    except GenerationReadinessError as exc:

        raise api_error(
            status_code=503,
            code="OLLAMA_UNAVAILABLE",
            message="The generation service is unavailable.",
        ) from exc

    return GenerationHealthResponse(
        model=LLM_MODEL,
    )


# ==================================================
# Internal document synchronization endpoints
# ==================================================

@app.put(
    "/internal/documents/{document_id}",
    response_model=DocumentIndexResponse,
    responses=DOCUMENT_WRITE_RESPONSES,
    tags=["Documents"],
)
def index_document_endpoint(
    document_id: Annotated[
        str,
        Path(min_length=1, pattern=r"\S"),
    ],
    request: DocumentIndexRequest,
    role: IngestionRole,
):

    if any(
        chunk.document_id != document_id
        for chunk in request.chunks
    ):

        raise api_error(
            status_code=422,
            code="DOCUMENT_ID_MISMATCH",
            message=(
                "Chunk document IDs must match "
                "the requested document ID."
            ),
        )

    if request.revision > MAX_SQLITE_INTEGER:

        raise api_error(
            status_code=422,
            code="INVALID_DOCUMENT_REQUEST",
            message="Document revision exceeds the supported limit.",
        )

    return execute_document_operation(
        "index_document",
        document_id,
        request,
    )


@app.delete(
    "/internal/documents/{document_id}",
    response_model=DocumentDeleteResponse,
    responses=DOCUMENT_WRITE_RESPONSES,
    tags=["Documents"],
)
def delete_document_endpoint(
    document_id: Annotated[
        str,
        Path(min_length=1, pattern=r"\S"),
    ],
    revision: Annotated[
        int,
        Query(
            ge=1,
            le=MAX_SQLITE_INTEGER,
        ),
    ],
    role: IngestionRole,
):

    return execute_document_operation(
        "delete_document",
        document_id,
        revision,
    )


@app.get(
    "/internal/documents",
    response_model=DocumentInventoryResponse,
    responses=DOCUMENT_READ_RESPONSES,
    tags=["Documents"],
)
def list_documents_endpoint(
    role: IngestionRole,
):

    return execute_document_operation(
        "list_documents",
    )


# ==================================================
# Authorized RAG query endpoint
# ==================================================

@app.post(
    "/rag/query",
    response_model=RAGQueryResponse,
    responses={
        **PROTECTED_RESPONSES,
        500: {
            "model": ErrorResponse,
            "description": "Internal RAG error",
        },
        502: {
            "model": ErrorResponse,
            "description": "Invalid generation response",
        },
        504: {
            "model": ErrorResponse,
            "description": "Generation timeout",
        },
    },
    tags=["RAG"],
)
def query_rag_endpoint(
    request: RAGQueryRequest,
    role: BackendRole,
):

    from rag.pipeline import query_authorized_rag

    from rag.embeddings import EmbeddingError

    from rag.generator import (
        GenerationError,
        OllamaUnavailableError,
        OllamaTimeoutError,
        InvalidOllamaResponseError,
    )

    service = getattr(
        app.state,
        "document_service",
        None,
    )

    if service is None:

        raise service_not_ready()

    try:

        return query_authorized_rag(
            request=request,
            document_service=service,
        )

    except OllamaTimeoutError as exc:

        logger.warning(
            "RAG generation timed out"
        )

        raise api_error(
            status_code=504,
            code="GENERATION_TIMEOUT",
            message="The generation request timed out.",
        ) from exc

    except OllamaUnavailableError as exc:

        logger.warning(
            "Ollama is unavailable"
        )

        raise api_error(
            status_code=503,
            code="OLLAMA_UNAVAILABLE",
            message="The generation service is unavailable.",
        ) from exc

    except InvalidOllamaResponseError as exc:

        logger.warning(
            "Invalid Ollama response"
        )

        raise api_error(
            status_code=502,
            code="INVALID_OLLAMA_RESPONSE",
            message="The generation service returned an invalid response.",
        ) from exc

    except GenerationError as exc:

        logger.warning(
            "Ollama generation failed"
        )

        raise api_error(
            status_code=502,
            code="INVALID_OLLAMA_RESPONSE",
            message="The generation request failed.",
        ) from exc

    except VectorStoreError as exc:

        logger.warning(
            "RAG vector search failed"
        )

        raise api_error(
            status_code=503,
            code="QDRANT_UNAVAILABLE",
            message="The vector store is unavailable.",
        ) from exc

    except EmbeddingError as exc:

        logger.warning(
            "RAG embedding generation failed"
        )

        raise api_error(
            status_code=503,
            code="SERVICE_NOT_READY",
            message="The embedding service is unavailable.",
        ) from exc

    except (
        RegistryError,
        DocumentConsistencyError,
    ) as exc:

        logger.warning(
            "RAG document verification failed"
        )

        raise api_error(
            status_code=503,
            code="SERVICE_NOT_READY",
            message="The document search scope could not be verified.",
        ) from exc

    except Exception as exc:

        logger.error(
            "Unexpected RAG query failure"
        )

        raise api_error(
            status_code=500,
            code="INTERNAL_ERROR",
            message="An internal RAG operation failed.",
        ) from exc


# ==================================================
# Secure request validation errors
# ==================================================

from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


@app.exception_handler(RequestValidationError)
async def secure_validation_error_handler(request, exc):

    allowed_locations = {
        "body",
        "query",
        "path",
        "header",
        "cookie",
        "question",
        "document_ids",
        "top_k",
        "score_threshold",
        "document_id",
        "revision",
        "fingerprint",
        "chunks",
        "chunk_id",
        "chunk_index",
        "filename",
        "source",
        "storage_key",
        "owner_id",
        "collection",
        "date",
        "text",
        "section",
        "char_count",
        "token_count",
        "merged_from",
        "page",
        "pages",
        "page_start",
        "page_end",
    }

    errors = []

    for error in exc.errors():

        location = []

        for item in error.get("loc", ()):

            if type(item) is int:

                location.append(item)

            elif (
                isinstance(item, str)
                and item in allowed_locations
            ):

                location.append(item)

            else:

                location.append("unknown_field")

        errors.append({
            "type": error.get(
                "type",
                "validation_error",
            ),
            "loc": location,
            "msg": "Invalid request value.",
        })

    return JSONResponse(
        status_code=422,
        content={"detail": errors},
    )
