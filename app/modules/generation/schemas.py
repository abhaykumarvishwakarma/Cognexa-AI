from pydantic import BaseModel, ConfigDict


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