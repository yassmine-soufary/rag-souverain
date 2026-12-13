
from pydantic import BaseModel, Field


class QueryRequest(BaseModel):

    question: str = Field(
        min_length=1,
        max_length=5000
    )


class SourceResponse(BaseModel):

    document_id: str
    filename: str

    chunk_id: str | None = None

    page: int | None = None

    pages: list[int] | None = None

    page_start: int | None = None

    page_end: int | None = None

    score: float | None = None


class QueryResponse(BaseModel):

    success: bool = True

    question: str

    answer: str

    sources: list[SourceResponse] = Field(
        default_factory=list
    )


class HealthResponse(BaseModel):

    status: str
