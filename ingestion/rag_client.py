
import json

from urllib.request import Request, urlopen
from urllib.parse import quote, urlencode
from urllib.error import HTTPError, URLError

from config import (
    RAG_ENGINE_URL,
    RAG_INTERNAL_TOKEN,
    RAG_HTTP_TIMEOUT
)


class RagClientError(RuntimeError):
    """Erreur de communication avec le moteur RAG."""

    def __init__(self, message, status_code=None):
        super().__init__(message)
        self.status_code = status_code


class RagClient:

    def __init__(
        self,
        base_url=RAG_ENGINE_URL,
        token=RAG_INTERNAL_TOKEN,
        timeout=RAG_HTTP_TIMEOUT
    ):

        self.base_url = base_url.rstrip("/")
        self.token = token
        self.timeout = timeout

    def _request(self, method, path, payload=None):

        if not self.token:
            raise RagClientError("Token interne RAG manquant")

        headers = {
            "Accept": "application/json",
            "Authorization": f"Bearer {self.token}"
        }

        data = None

        if payload is not None:

            headers["Content-Type"] = "application/json"

            data = json.dumps(
                payload,
                ensure_ascii=False
            ).encode("utf-8")

        request = Request(
            url=self.base_url + path,
            data=data,
            headers=headers,
            method=method
        )

        try:

            with urlopen(
                request,
                timeout=self.timeout
            ) as response:

                content = response.read()

                if not content:
                    raise RagClientError(
                        "Confirmation RAG manquante"
                    )

                result = json.loads(
                    content.decode("utf-8")
                )

                if not isinstance(result, dict):
                    raise RagClientError(
                        "Format de reponse RAG invalide"
                    )

                return result

        except HTTPError as exc:

            status_code = exc.code
            exc.close()

            raise RagClientError(
                f"Erreur HTTP RAG : {status_code}",
                status_code=status_code
            ) from exc

        except (URLError, TimeoutError, OSError) as exc:

            raise RagClientError(
                "Moteur RAG indisponible"
            ) from exc

        except (ValueError, UnicodeError) as exc:

            raise RagClientError(
                "Reponse JSON RAG invalide"
            ) from exc

    def health(self):

        return self._request(
            "GET",
            "/health"
        )

    def index_document(
        self,
        document_id,
        revision,
        fingerprint,
        chunks
    ):

        if not document_id or revision < 1:
            raise ValueError("Document ou revision invalide")

        if not chunks:
            raise ValueError("Liste de chunks vide")

        if any(
            c.get("document_id") != document_id
            for c in chunks
        ):
            raise ValueError("Document ID incoherent")

        path = (
            "/internal/documents/"
            + quote(document_id, safe="")
        )

        payload = {
            "revision": revision,
            "fingerprint": fingerprint,
            "chunks": chunks
        }

        result = self._request(
            "PUT",
            path,
            payload
        )

        if (
            result.get("document_id") != document_id
            or result.get("revision") != revision
            or result.get("status") != "indexed"
            or result.get("chunk_count") != len(chunks)
        ):
            raise RagClientError(
                "Confirmation d'indexation incoherente"
            )

        return result

    def delete_document(
        self,
        document_id,
        revision
    ):

        if not document_id or revision < 1:
            raise ValueError("Document ou revision invalide")

        path = (
            "/internal/documents/"
            + quote(document_id, safe="")
            + "?"
            + urlencode({"revision": revision})
        )

        result = self._request(
            "DELETE",
            path
        )

        if (
            result.get("document_id") != document_id
            or result.get("revision") != revision
            or result.get("status") != "deleted"
        ):
            raise RagClientError(
                "Confirmation de suppression incoherente"
            )

        return result

    def list_documents(self):

        result = self._request(
            "GET",
            "/internal/documents"
        )

        documents = result.get("documents")

        if not isinstance(documents, list):
            raise RagClientError(
                "Liste des documents RAG invalide"
            )

        return documents
