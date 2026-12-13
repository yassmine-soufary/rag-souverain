"""Coordinate persistent document state and vector operations."""

from threading import RLock

from rag.registry import (
    DocumentRegistry,
    DocumentStatus,
    compute_payload_hash,
)

from rag.schemas import (
    DocumentIndexRequest,
    DocumentIndexResponse,
    DocumentDeleteResponse,
    DocumentInventoryItem,
    DocumentInventoryResponse,
)


_DOCUMENT_MUTATION_LOCK = RLock()


class DocumentServiceError(RuntimeError):
    """Base exception for document service operations."""


class DocumentConsistencyError(DocumentServiceError):
    """Persistent state and vector data are inconsistent."""


class VectorStoreError(DocumentServiceError):
    """A vector store operation failed."""


class DocumentService:
    """Coordinate SQLite and Qdrant document synchronization."""

    def __init__(self, registry: DocumentRegistry):

        if not isinstance(registry, DocumentRegistry):
            raise TypeError(
                "registry must be a DocumentRegistry"
            )

        self.registry = registry
        self._mutation_lock = _DOCUMENT_MUTATION_LOCK

    @staticmethod
    def _vector_call(operation, *args, **kwargs):

        try:
            return operation(*args, **kwargs)

        except Exception as exc:

            raise VectorStoreError(
                "Vector operation failed."
            ) from exc

    def _verify_index(self, document_id, chunks):

        from rag import indexer

        actual = self._vector_call(
            indexer.get_document_payloads,
            document_id,
        )

        expected = {
            chunk["chunk_id"]: chunk
            for chunk in chunks
        }

        if set(actual) != set(expected):
            return False

        ordered_payloads = [
            actual[chunk["chunk_id"]]
            for chunk in chunks
        ]

        try:

            return compute_payload_hash(
                ordered_payloads
            ) == compute_payload_hash(chunks)

        except ValueError:
            return False

    def index_document(
        self,
        document_id: str,
        request: DocumentIndexRequest,
    ) -> DocumentIndexResponse:

        from rag import indexer

        if not isinstance(
            request,
            DocumentIndexRequest,
        ):
            raise TypeError(
                "Invalid document index request."
            )

        request = DocumentIndexRequest.model_validate(
            request.model_dump(mode="python")
        )

        chunks = [
            chunk.model_dump(mode="json")
            for chunk in request.chunks
        ]

        if any(
            chunk["document_id"] != document_id
            for chunk in chunks
        ):
            raise ValueError(
                "Document ID mismatch."
            )

        chunk_ids = [
            chunk["chunk_id"]
            for chunk in chunks
        ]

        payload_hash = compute_payload_hash(chunks)

        with self._mutation_lock:

            record = self.registry.begin_index(
                document_id,
                request.revision,
                request.fingerprint,
                payload_hash,
                chunk_ids,
            )

            if record.status is DocumentStatus.INDEXED:

                try:

                    consistent = self._verify_index(
                        document_id,
                        chunks,
                    )

                except VectorStoreError:

                    self.registry.reopen_index(
                        document_id,
                        request.revision,
                        request.fingerprint,
                        payload_hash,
                    )

                    raise

                if consistent:

                    return DocumentIndexResponse(
                        document_id=document_id,
                        revision=record.revision,
                        chunk_count=record.chunk_count,
                    )

                record = self.registry.reopen_index(
                    document_id,
                    request.revision,
                    request.fingerprint,
                    payload_hash,
                )

            if record.status is not DocumentStatus.PENDING_INDEX:

                raise DocumentConsistencyError(
                    "Expected pending index operation."
                )

            self._vector_call(
                indexer.ensure_chunk_ownership,
                document_id,
                chunk_ids,
            )

            self._vector_call(
                indexer.index_document,
                chunks,
            )

            if not self._verify_index(
                document_id,
                chunks,
            ):

                raise DocumentConsistencyError(
                    "Indexed payload verification failed."
                )

            record = self.registry.finalize_index(
                document_id,
                request.revision,
                request.fingerprint,
                payload_hash,
            )

            return DocumentIndexResponse(
                document_id=document_id,
                revision=record.revision,
                chunk_count=record.chunk_count,
            )


    def delete_document(
        self,
        document_id: str,
        revision: int,
    ) -> DocumentDeleteResponse:
        """Delete document vectors and persist a tombstone."""

        from rag import indexer

        with self._mutation_lock:

            record = self.registry.begin_delete(
                document_id,
                revision,
            )

            if record.status is DocumentStatus.DELETED:

                try:

                    remaining = self._vector_call(
                        indexer.get_document_payloads,
                        document_id,
                    )

                except VectorStoreError:

                    self.registry.reopen_delete(
                        document_id,
                        revision,
                    )

                    raise

                if not remaining:

                    return DocumentDeleteResponse(
                        document_id=document_id,
                        revision=record.revision,
                    )

                record = self.registry.reopen_delete(
                    document_id,
                    revision,
                )

            if record.status is not DocumentStatus.PENDING_DELETE:

                raise DocumentConsistencyError(
                    "Expected pending deletion operation."
                )

            self._vector_call(
                indexer.delete_document,
                document_id,
            )

            remaining = self._vector_call(
                indexer.get_document_payloads,
                document_id,
            )

            if remaining:

                raise DocumentConsistencyError(
                    "Document vectors remain after deletion."
                )

            record = self.registry.finalize_delete(
                document_id,
                revision,
            )

            return DocumentDeleteResponse(
                document_id=document_id,
                revision=record.revision,
            )


    def list_documents(
        self,
    ) -> DocumentInventoryResponse:
        """Return persistent revisions and actual vector inventory."""

        from rag import indexer

        with self._mutation_lock:

            records = self.registry.list_documents()

            actual_documents = self._vector_call(
                indexer.get_all_document_payloads
            )

            known_ids = {
                record.document_id
                for record in records
            }

            unknown_ids = (
                set(actual_documents) - known_ids
            )

            if unknown_ids:

                raise DocumentConsistencyError(
                    "Qdrant contains unregistered documents."
                )

            items = []

            for record in records:

                actual = actual_documents.get(
                    record.document_id,
                    {},
                )

                actual_ids = sorted(actual)

                status = record.api_status

                if record.status is DocumentStatus.INDEXED:

                    consistent = (
                        set(actual_ids)
                        == set(record.chunk_ids)
                    )

                    if consistent:

                        ordered_payloads = [
                            actual[chunk_id]
                            for chunk_id in record.chunk_ids
                        ]

                        try:

                            consistent = (
                                compute_payload_hash(
                                    ordered_payloads
                                )
                                == record.payload_hash
                            )

                        except ValueError:

                            consistent = False

                    if not consistent:

                        status = "pending"

                elif record.status is DocumentStatus.DELETED:

                    if actual_ids:

                        status = "pending"

                items.append(
                    DocumentInventoryItem(
                        document_id=record.document_id,
                        revision=record.revision,
                        fingerprint=record.fingerprint,
                        status=status,
                        chunk_count=len(actual_ids),
                        chunk_ids=actual_ids,
                    )
                )

            return DocumentInventoryResponse(
                documents=items
            )


    def prepare_search_scope(
        self,
        document_ids: list[str],
    ) -> dict:
        """Build a verified snapshot of searchable documents."""

        if not isinstance(document_ids, list):
            raise ValueError(
                "document_ids must be a list."
            )

        if any(
            not isinstance(document_id, str)
            or not document_id.strip()
            or chr(0) in document_id
            for document_id in document_ids
        ):
            raise ValueError(
                "Invalid authorized document ID."
            )

        document_ids = list(
            dict.fromkeys(document_ids)
        )

        if not document_ids:
            return {}

        from rag import indexer

        scope = {}

        with self._mutation_lock:

            records = (
                self.registry.get_searchable_documents(
                    document_ids
                )
            )

            for record in records:

                if record.document_id not in document_ids:
                    raise DocumentConsistencyError(
                        "Registry returned an unauthorized document."
                    )

                if record.status is not DocumentStatus.INDEXED:
                    raise DocumentConsistencyError(
                        "Registry returned a non-searchable document."
                    )

                actual = self._vector_call(
                    indexer.get_document_payloads,
                    record.document_id,
                )

                if set(actual) != set(record.chunk_ids):
                    continue

                ordered_payloads = [
                    actual[chunk_id]
                    for chunk_id in record.chunk_ids
                ]

                try:

                    actual_hash = compute_payload_hash(
                        ordered_payloads
                    )

                except ValueError:

                    continue

                if actual_hash != record.payload_hash:
                    continue

                scope[record.document_id] = {
                    "revision": record.revision,
                    "fingerprint": record.fingerprint,
                    "payload_hash": record.payload_hash,
                    "chunk_ids": record.chunk_ids,
                    "payloads": actual,
                }

        return scope


    def verify_search_scope(
        self,
        expected_scope: dict,
    ) -> bool:
        """Revalidate documents used during RAG generation."""

        if not isinstance(expected_scope, dict):

            raise ValueError(
                "Invalid expected search scope."
            )

        if not expected_scope:

            return True

        with self._mutation_lock:

            current_scope = self.prepare_search_scope(
                list(expected_scope)
            )

            if set(current_scope) != set(expected_scope):

                return False

            for document_id, expected in expected_scope.items():

                current = current_scope[document_id]

                if current["revision"] != expected["revision"]:

                    return False

                if current["fingerprint"] != expected["fingerprint"]:

                    return False

                if current["payload_hash"] != expected["payload_hash"]:

                    return False

                if current["chunk_ids"] != expected["chunk_ids"]:

                    return False

            return True
