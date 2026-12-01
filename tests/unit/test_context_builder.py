import pytest

from app.integrations.vectorstores.pinecone import VectorSearchResult
from app.modules.generation.context_builder import ContextBuilder


def create_result(
    vector_id: str = "doc-1:0",
    document_id: str = "doc-1",
    chunk_index: int = 0,
    page_number: int | None = 1,
    content: str = "Company leave policy allows 20 days of annual leave.",
    token_count: int = 12,
    score: float = 0.95,
) -> VectorSearchResult:
    return VectorSearchResult(
        vector_id=vector_id,
        document_id=document_id,
        chunk_index=chunk_index,
        page_number=page_number,
        content=content,
        token_count=token_count,
        score=score,
    )


def test_build_context_preserves_result_order() -> None:
    builder = ContextBuilder()

    results = [
        create_result(vector_id="doc-1:0", chunk_index=0, content="First chunk."),
        create_result(vector_id="doc-1:1", chunk_index=1, content="Second chunk."),
    ]

    context = builder.build(results)

    assert len(context.sources) == 2
    assert context.sources[0].vector_id == "doc-1:0"
    assert context.sources[1].vector_id == "doc-1:1"


def test_build_context_removes_duplicate_chunks() -> None:
    builder = ContextBuilder()

    results = [
        create_result(content="Company provides annual leave."),
        create_result(
            vector_id="doc-1:1",
            chunk_index=1,
            content="Company provides annual leave.",
        ),
    ]

    context = builder.build(results)

    assert len(context.sources) == 1
    assert context.duplicate_chunks == 1


def test_build_context_preserves_source_metadata() -> None:
    builder = ContextBuilder()

    result = create_result(
        document_id="doc-123",
        vector_id="doc-123:4",
        chunk_index=4,
        page_number=7,
        score=0.89,
    )

    context = builder.build([result])
    source = context.sources[0]

    assert source.document_id == "doc-123"
    assert source.vector_id == "doc-123:4"
    assert source.chunk_index == 4
    assert source.page_number == 7
    assert source.retrieval_score == 0.89


def test_build_context_respects_token_budget() -> None:
    builder = ContextBuilder(max_tokens=1)

    results = [
        create_result(content="This chunk exceeds the available token budget."),
    ]

    context = builder.build(results)

    assert context.sources == []
    assert context.context_text == ""
    assert context.total_tokens == 0
    assert context.budget_skipped_chunks == 1


def test_build_context_respects_max_chunks() -> None:
    builder = ContextBuilder(max_chunks=2)

    results = [
        create_result(vector_id="doc-1:0", chunk_index=0, content="First chunk."),
        create_result(vector_id="doc-1:1", chunk_index=1, content="Second chunk."),
        create_result(vector_id="doc-1:2", chunk_index=2, content="Third chunk."),
    ]

    context = builder.build(results)

    assert len(context.sources) == 2


def test_build_context_handles_empty_results() -> None:
    builder = ContextBuilder()

    context = builder.build([])

    assert context.sources == []
    assert context.context_text == ""
    assert context.total_tokens == 0
    assert context.duplicate_chunks == 0


def test_build_context_skips_empty_chunks() -> None:
    builder = ContextBuilder()

    results = [
        create_result(content="   "),
        create_result(
            vector_id="doc-1:1",
            chunk_index=1,
            content="Valid document content.",
        ),
    ]

    context = builder.build(results)

    assert len(context.sources) == 1
    assert context.sources[0].chunk_index == 1
    assert context.budget_skipped_chunks == 1


def test_context_builder_rejects_invalid_configuration() -> None:
    with pytest.raises(ValueError):
        ContextBuilder(max_tokens=0)

    with pytest.raises(ValueError):
        ContextBuilder(max_chunks=0)


        