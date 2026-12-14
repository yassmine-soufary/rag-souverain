
"""Pydantic schemas for the internal RAG REST API."""

from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictInt,
    StrictStr,
    StringConstraints,
    field_validator,
    model_validator
)

from rag.config import (
    DEFAULT_TOP_K,
    MAX_TOP_K
)

from rag.config import (
    MAX_QUESTION_LENGTH,
    MAX_QUERY_DOCUMENTS,
    MAX_INDEX_CHUNKS,
)


# ==================================================
# Reusable field types
# ==================================================

NonEmptyString = Annotated[
    StrictStr,
    StringConstraints(
        pattern=r"\S",
        min_length=1
    )
]

PositiveInteger = Annotated[
    StrictInt,
    Field(ge=1)
]

NonNegativeInteger = Annotated[
    StrictInt,
    Field(ge=0)
]

Fingerprint = Annotated[
    StrictStr,
    StringConstraints(
        min_length=64,
        max_length=64,
        pattern=r"^[0-9a-fA-F]{64}$"
    )
]

SimilarityScore = Annotated[
    float,
    Field(
        strict=True,
        ge=-1.0,
        le=1.0,
        allow_inf_nan=False
    )
]


# ==================================================
# Common schema configuration
# ==================================================

class APISchema(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        strict=True
    )


# ==================================================
# Page metadata
# ==================================================

class PageMetadata(APISchema):

    page: PositiveInteger | None = None

    pages: list[PositiveInteger] = Field(
        default_factory=list
    )

    page_start: PositiveInteger | None = None

    page_end: PositiveInteger | None = None

    @model_validator(mode="after")
    def validate_page_metadata(self):

        if len(self.pages) != len(set(self.pages)):
            raise ValueError(
                "Duplicate page numbers"
            )

        if self.pages != sorted(self.pages):
            raise ValueError(
                "Pages must be ordered"
            )

        if not self.pages:

            if any(
                value is not None
                for value in (
                    self.page,
                    self.page_start,
                    self.page_end
                )
            ):
                raise ValueError(
                    "Page metadata requires a pages list"
                )

            return self

        if (
            self.page is not None
            and self.page not in self.pages
        ):
            raise ValueError(
                "Page must belong to pages"
            )

        if (
            self.page_start is not None
            and self.page_start != self.pages[0]
        ):
            raise ValueError(
                "Invalid page_start"
            )

        if (
            self.page_end is not None
            and self.page_end != self.pages[-1]
        ):
            raise ValueError(
                "Invalid page_end"
            )

        return self


# ==================================================
# Chunk payload
# ==================================================

class ChunkPayload(PageMetadata):

    chunk_id: NonEmptyString

    chunk_index: NonNegativeInteger

    document_id: NonEmptyString

    filename: NonEmptyString

    source: NonEmptyString

    storage_key: NonEmptyString

    owner_id: NonEmptyString

    collection: NonEmptyString

    date: NonEmptyString

    text: NonEmptyString

    section: StrictStr | None = None

    char_count: NonNegativeInteger

    token_count: NonNegativeInteger

    merged_from: list[StrictStr] = Field(
        default_factory=list
    )

    @field_validator("chunk_id")
    @classmethod
    def validate_chunk_id(cls, value):

        try:
            parsed = UUID(value)

        except ValueError as exc:

            raise ValueError(
                "chunk_id must be a valid UUID"
            ) from exc

        if value != str(parsed):
            raise ValueError(
                "chunk_id must use canonical UUID format"
            )

        return value


# ==================================================
# Document indexing
# ==================================================

class DocumentIndexRequest(APISchema):

    revision: PositiveInteger

    fingerprint: Fingerprint

    chunks: list[ChunkPayload] = Field(
        min_length=1,
        max_length=MAX_INDEX_CHUNKS,
    )

    @field_validator("fingerprint")
    @classmethod
    def normalize_fingerprint(cls, value):

        return value.lower()

    @model_validator(mode="after")
    def validate_document_chunks(self):

        first = self.chunks[0]

        chunk_ids = set()

        for chunk in self.chunks:

            if chunk.document_id != first.document_id:
                raise ValueError(
                    "All chunks must belong "
                    "to the same document"
                )

            if chunk.owner_id != first.owner_id:
                raise ValueError(
                    "Inconsistent document ownership"
                )

            if chunk.collection != first.collection:
                raise ValueError(
                    "Inconsistent document collection"
                )

            if chunk.storage_key != first.storage_key:
                raise ValueError(
                    "Inconsistent document storage key"
                )

            if chunk.filename != first.filename:
                raise ValueError(
                    "Inconsistent document filename"
                )

            if chunk.chunk_id in chunk_ids:
                raise ValueError(
                    "Duplicate chunk_id detected"
                )

            chunk_ids.add(chunk.chunk_id)

        return self


class DocumentIndexResponse(APISchema):

    document_id: NonEmptyString

    revision: PositiveInteger

    status: Literal["indexed"] = "indexed"

    chunk_count: PositiveInteger


# ==================================================
# Document deletion
# ==================================================

class DocumentDeleteResponse(APISchema):

    document_id: NonEmptyString

    revision: PositiveInteger

    status: Literal["deleted"] = "deleted"


# ==================================================
# Document inventory
# ==================================================

class DocumentInventoryItem(APISchema):

    document_id: NonEmptyString

    revision: PositiveInteger

    fingerprint: Fingerprint | None

    status: Literal[
        "indexed",
        "pending",
        "deleted"
    ]

    chunk_count: NonNegativeInteger

    chunk_ids: list[NonEmptyString]

    @model_validator(mode="after")
    def validate_inventory(self):

        if self.chunk_count != len(self.chunk_ids):
            raise ValueError(
                "chunk_count does not match chunk_ids"
            )

        if len(self.chunk_ids) != len(set(self.chunk_ids)):
            raise ValueError(
                "Duplicate inventory chunk IDs"
            )

        if (
            self.status == "indexed"
            and self.fingerprint is None
        ):
            raise ValueError(
                "Indexed document requires a fingerprint"
            )

        if (
            self.status == "deleted"
            and self.fingerprint is not None
        ):
            raise ValueError(
                "Deleted document fingerprint must be null"
            )

        return self


class DocumentInventoryResponse(APISchema):

    documents: list[DocumentInventoryItem]

    @model_validator(mode="after")
    def validate_unique_documents(self):

        document_ids = [
            document.document_id
            for document in self.documents
        ]

        if len(document_ids) != len(set(document_ids)):
            raise ValueError(
                "Duplicate document IDs in inventory"
            )

        return self


# ==================================================
# Authorized RAG query
# ==================================================

class RAGQueryRequest(APISchema):

    question: NonEmptyString = Field(
        max_length=MAX_QUESTION_LENGTH,
    )

    document_ids: list[NonEmptyString] = Field(
        max_length=MAX_QUERY_DOCUMENTS,
    )

    top_k: Annotated[
        StrictInt,
        Field(
            ge=1,
            le=MAX_TOP_K
        )
    ] = DEFAULT_TOP_K

    score_threshold: SimilarityScore | None = None

    @field_validator("question")
    @classmethod
    def normalize_question(cls, value):

        return value.strip()

    @field_validator(
        "score_threshold",
        mode="before"
    )
    @classmethod
    def validate_threshold_type(cls, value):

        if value is None:
            return value

        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
        ):
            raise ValueError(
                "score_threshold must be a number or null"
            )

        return value


class RAGSource(PageMetadata):

    document_id: NonEmptyString

    filename: NonEmptyString

    chunk_id: NonEmptyString

    score: SimilarityScore


class RAGQueryResponse(APISchema):

    success: Literal[True] = True

    answer: NonEmptyString

    sources: list[RAGSource]


# ==================================================
# Health responses
# ==================================================

class HealthResponse(APISchema):

    status: Literal["ok"] = "ok"


class GenerationHealthResponse(HealthResponse):

    model: NonEmptyString


# ==================================================
# Structured application errors
# ==================================================

class ErrorDetail(APISchema):

    code: NonEmptyString

    message: NonEmptyString

    document_id: NonEmptyString | None = None

    received_revision: PositiveInteger | None = None

    current_revision: PositiveInteger | None = None


class ErrorResponse(APISchema):

    detail: ErrorDetail
