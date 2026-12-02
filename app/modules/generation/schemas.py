from pydantic import BaseModel, ConfigDict, Field, field_validator


class ContextSource(BaseModel):
    """Metadata and evidence for one selected context source."""

    model_config = ConfigDict(frozen=True)

    source_id: str
    document_id: str
    vector_id: str
    chunk_index: int
    page_number: int | None
    content: str
    token_count: int
    retrieval_score: float


class ContextBundle(BaseModel):
    """Formatted context and source references for LLM generation."""

    model_config = ConfigDict(frozen=True)

    context_text: str
    sources: list[ContextSource]
    total_tokens: int
    duplicate_chunks: int
    budget_skipped_chunks: int


class CitationReference(BaseModel):
    """A validated citation mapped to its original document source."""

    model_config = ConfigDict(frozen=True)

    source_id: str
    document_id: str
    vector_id: str
    chunk_index: int
    page_number: int | None


class CitationValidationResult(BaseModel):
    """Result of validating citations in an LLM-generated answer."""

    model_config = ConfigDict(frozen=True)

    answer: str
    citations: list[CitationReference]
    invalid_citations: list[str]
    has_citations: bool
    is_valid: bool



class GenerationRequest(BaseModel):
    """Request payload for document-based question answering."""

    question: str = Field(min_length=1, max_length=4000)
    top_k: int = Field(default=20, ge=1, le=100)
    max_tokens: int = Field(default=2048, ge=1, le=4096)
    temperature: float = Field(default=0.2, ge=0.0, le=2.0)

    @field_validator("question")
    @classmethod
    def validate_question(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Question cannot be empty.")
        return normalized


class GenerationResponse(BaseModel):
    """Evidence-grounded answer returned to the user."""

    answer: str
    citations: list[CitationReference]
    has_citations: bool

