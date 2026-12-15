"""Operational health checks for the sovereign RAG engine."""

import requests

from qdrant_client import QdrantClient, models

from rag.config import (
    QDRANT_URL,
    COLLECTION_NAME,
    VECTOR_SIZE,
    HEALTH_CHECK_TIMEOUT,
)

from rag.document_service import DocumentService

from rag.embeddings import is_model_loaded


class HealthCheckError(RuntimeError):
    """Base error for operational health checks."""


class ReadinessError(HealthCheckError):
    """The document service is not ready."""


class GenerationReadinessError(HealthCheckError):
    """The generation service is not ready."""


def check_liveness() -> None:
    """Confirm that the application process can respond."""

    return None


def check_registry_readiness(registry) -> None:
    """Verify access to the initialized SQLite registry."""

    try:

        with registry._open_existing() as connection:

            result = connection.execute(
                "SELECT 1"
            ).fetchone()

            if result is None or result[0] != 1:

                raise RuntimeError(
                    "Invalid registry health response."
                )

    except Exception as exc:

        raise ReadinessError(
            "The document registry is unavailable."
        ) from exc


def check_qdrant_readiness() -> None:
    """Verify Qdrant availability and collection compatibility."""

    health_client = None

    try:

        response = requests.get(
            QDRANT_URL.rstrip("/") + "/readyz",
            timeout=HEALTH_CHECK_TIMEOUT,
            allow_redirects=False,
        )

        if response.status_code != 200:

            raise RuntimeError(
                "Qdrant is not ready."
            )

        health_client = QdrantClient(
            url=QDRANT_URL,
            timeout=HEALTH_CHECK_TIMEOUT,
            check_compatibility=False,
        )

        info = health_client.get_collection(
            COLLECTION_NAME
        )

        vectors_config = info.config.params.vectors

        if (
            not isinstance(
                vectors_config,
                models.VectorParams,
            )
            or vectors_config.size != VECTOR_SIZE
            or vectors_config.distance != models.Distance.COSINE
        ):

            raise RuntimeError(
                "Incompatible vector collection."
            )

        if info.status == models.CollectionStatus.RED:

            raise RuntimeError(
                "The vector collection is unhealthy."
            )

    except Exception as exc:

        raise ReadinessError(
            "The vector store is unavailable."
        ) from exc

    finally:

        if health_client is not None:

            try:
                health_client.close()
            except Exception:
                import logging

                logging.getLogger(__name__).warning(
                    "Qdrant health client cleanup failed"
                )


def check_embedding_readiness() -> None:
    """Verify that the embedding model has been loaded."""

    if not is_model_loaded():

        raise ReadinessError(
            "The embedding model is not initialized."
        )


def check_readiness(document_service) -> None:
    """Verify readiness of all document dependencies."""

    if not isinstance(
        document_service,
        DocumentService,
    ):

        raise ReadinessError(
            "Document service is not initialized."
        )

    check_registry_readiness(
        document_service.registry
    )

    check_qdrant_readiness()

    check_embedding_readiness()


def check_generation_readiness() -> None:
    """Verify Ollama availability and configured model presence."""

    from rag.config import (
        OLLAMA_BASE_URL,
        LLM_MODEL,
    )

    try:

        response = requests.get(
            OLLAMA_BASE_URL.rstrip("/") + "/api/tags",
            timeout=HEALTH_CHECK_TIMEOUT,
            allow_redirects=False,
        )

        if response.status_code != 200:

            raise GenerationReadinessError(
                "Ollama is unavailable."
            )

        data = response.json()

        if not isinstance(data, dict):

            raise GenerationReadinessError(
                "Invalid Ollama model inventory."
            )

        available_models = data.get("models")

        if not isinstance(available_models, list):

            raise GenerationReadinessError(
                "Invalid Ollama model inventory."
            )

        model_names = set()

        for entry in available_models:

            if not isinstance(entry, dict):

                raise GenerationReadinessError(
                    "Invalid Ollama model entry."
                )

            name = entry.get("name") or entry.get("model")

            if not isinstance(name, str) or not name.strip():

                raise GenerationReadinessError(
                    "Invalid Ollama model name."
                )

            model_names.add(name.strip())

        configured_model = LLM_MODEL.strip()

        last_component = configured_model.rsplit("/", 1)[-1]

        if ":" not in last_component:

            configured_model += ":latest"

        if configured_model not in model_names:

            raise GenerationReadinessError(
                "The configured generation model is unavailable."
            )

    except GenerationReadinessError:

        raise

    except Exception as exc:

        raise GenerationReadinessError(
            "The generation service is unavailable."
        ) from exc
