import pytest

from app.integrations.vectorstores.pinecone import VectorSearchResult
from app.modules.generation.citations import CitationValidator
from app.modules.generation.context_builder import ContextBuilder
from app.modules.generation.schemas import ContextBundle


def create_result(
    vector_id: str,
    document_id: str,
    chunk_index: int,
    page_number: int | None,
    content: str,
) -> VectorSearchResult:
    return VectorSearchResult(
        vector_id=vector_id,
        document_id=document_id,
        chunk_index=chunk_index,
        page_number=page_number,
        content=content,
        token_count=10,
        score=0.95,
    )


@pytest.fixture
def context_bundle() -> ContextBundle:
    results = [
        create_result(
            vector_id="doc-1:0",
            document_id="doc-1",
            chunk_index=0,
            page_number=5,
            content="Employees receive annual leave.",
        ),
        create_result(
            vector_id="doc-2:1",
            document_id="doc-2",
            chunk_index=1,
            page_number=3,
            content="Employees receive sick leave.",
        ),
    ]

    return ContextBuilder().build(results)


def test_valid_citations_are_mapped_to_sources(context_bundle: ContextBundle) -> None:
    validator = CitationValidator()

    result = validator.validate(
        "Employees receive annual leave [S1].",
        context_bundle,
    )

    assert result.is_valid is True
    assert result.has_citations is True
    assert len(result.citations) == 1
    assert result.citations[0].source_id == "S1"
    assert result.citations[0].document_id == "doc-1"
    assert result.citations[0].page_number == 5
    assert result.invalid_citations == []


def test_invalid_citations_are_detected(context_bundle: ContextBundle) -> None:
    validator = CitationValidator()

    result = validator.validate(
        "Employees receive annual leave [S5].",
        context_bundle,
    )

    assert result.is_valid is False
    assert result.invalid_citations == ["S5"]
    assert result.citations == []


def test_multiple_valid_citations_are_extracted(context_bundle: ContextBundle) -> None:
    validator = CitationValidator()

    result = validator.validate(
        "Annual leave is available [S1]. Sick leave is also available [S2].",
        context_bundle,
    )

    assert result.is_valid is True
    assert len(result.citations) == 2
    assert [citation.source_id for citation in result.citations] == ["S1", "S2"]


def test_duplicate_citations_are_deduplicated(context_bundle: ContextBundle) -> None:
    validator = CitationValidator()

    result = validator.validate(
        "Annual leave [S1]. More details are available [S1].",
        context_bundle,
    )

    assert result.is_valid is True
    assert len(result.citations) == 1


def test_repeated_invalid_citations_are_deduplicated(context_bundle: ContextBundle) -> None:
    validator = CitationValidator()

    result = validator.validate(
        "First claim [S5]. Second claim [S5].",
        context_bundle,
    )

    assert result.is_valid is False
    assert result.invalid_citations == ["S5"]


def test_mixed_valid_and_invalid_citations(context_bundle: ContextBundle) -> None:
    validator = CitationValidator()

    result = validator.validate(
        "Annual leave [S1]. Another claim [S9].",
        context_bundle,
    )

    assert result.is_valid is False
    assert len(result.citations) == 1
    assert result.invalid_citations == ["S9"]


def test_answer_without_citations_is_allowed_by_default(context_bundle: ContextBundle) -> None:
    validator = CitationValidator()

    result = validator.validate(
        "Employees receive annual leave.",
        context_bundle,
    )

    assert result.is_valid is True
    assert result.has_citations is False
    assert result.citations == []


def test_answer_without_citations_fails_when_required(context_bundle: ContextBundle) -> None:
    validator = CitationValidator()

    result = validator.validate(
        "Employees receive annual leave.",
        context_bundle,
        require_citations=True,
    )

    assert result.is_valid is False
    assert result.has_citations is False


def test_empty_answer_is_rejected(context_bundle: ContextBundle) -> None:
    validator = CitationValidator()

    with pytest.raises(ValueError, match="Generated answer cannot be empty"):
        validator.validate("   ", context_bundle)


def test_empty_context_rejects_unknown_citation() -> None:
    validator = CitationValidator()
    context = ContextBuilder().build([])

    result = validator.validate(
        "The company provides annual leave [S1].",
        context,
    )

    assert result.is_valid is False
    assert result.invalid_citations == ["S1"]


def test_full_width_lenticular_citations_are_recognized(
    context_bundle: ContextBundle,
) -> None:
    validator = CitationValidator()

    result = validator.validate(
        "Employees receive annual leave 【S1】.",
        context_bundle,
    )

    assert result.is_valid is True
    assert result.has_citations is True
    assert [citation.source_id for citation in result.citations] == ["S1"]
    assert result.citations[0].document_id == "doc-1"
    assert result.invalid_citations == []


def test_full_width_square_citations_are_recognized(
    context_bundle: ContextBundle,
) -> None:
    validator = CitationValidator()

    result = validator.validate(
        "Employees receive sick leave ［S2］.",
        context_bundle,
    )

    assert result.is_valid is True
    assert [citation.source_id for citation in result.citations] == ["S2"]
    assert result.citations[0].document_id == "doc-2"
    assert result.citations[0].page_number == 3


def test_multiple_full_width_citations_are_extracted(
    context_bundle: ContextBundle,
) -> None:
    validator = CitationValidator()

    result = validator.validate(
        "Annual leave 【S1】. Sick leave 【S2】.",
        context_bundle,
    )

    assert result.is_valid is True
    assert [citation.source_id for citation in result.citations] == ["S1", "S2"]


def test_mixed_ascii_and_full_width_citations_are_extracted(
    context_bundle: ContextBundle,
) -> None:
    validator = CitationValidator()

    result = validator.validate(
        "Annual leave [S1]. Sick leave 【S2】.",
        context_bundle,
    )

    assert result.is_valid is True
    assert [citation.source_id for citation in result.citations] == ["S1", "S2"]


def test_duplicate_citations_across_bracket_styles_are_deduplicated(
    context_bundle: ContextBundle,
) -> None:
    validator = CitationValidator()

    result = validator.validate(
        "Annual leave [S1]. More details are available 【S1】.",
        context_bundle,
    )

    assert result.is_valid is True
    assert len(result.citations) == 1
    assert result.citations[0].source_id == "S1"


def test_unknown_full_width_citation_is_invalid(
    context_bundle: ContextBundle,
) -> None:
    validator = CitationValidator()

    result = validator.validate(
        "The company provides 50 days of leave 【S999】.",
        context_bundle,
    )

    assert result.is_valid is False
    assert result.has_citations is True
    assert result.citations == []
    assert result.invalid_citations == ["S999"]


def test_multi_digit_full_width_citation_is_recognized() -> None:
    results = [
        create_result(
            vector_id=f"doc-{index}:0",
            document_id=f"doc-{index}",
            chunk_index=0,
            page_number=1,
            content=f"Policy detail number {index}.",
        )
        for index in range(1, 11)
    ]
    context = ContextBuilder(max_chunks=10).build(results)

    result = CitationValidator().validate(
        "Policy detail 【S10】.",
        context,
    )

    assert result.is_valid is True
    assert [citation.source_id for citation in result.citations] == ["S10"]
    assert result.citations[0].document_id == "doc-10"


def test_original_answer_is_preserved_when_normalizing(
    context_bundle: ContextBundle,
) -> None:
    answer = "Employees receive annual leave 【S1】."

    result = CitationValidator().validate(answer, context_bundle)

    assert result.answer == answer


@pytest.mark.parametrize(
    "answer",
    [
        "Claim [S1.",
        "Claim 【S1.",
        "Claim [S1】.",
        "Claim 【S1].",
        "Claim [S].",
        "Claim 【】.",
    ],
)
def test_malformed_citations_are_not_accepted(
    answer: str,
    context_bundle: ContextBundle,
) -> None:
    result = CitationValidator().validate(
        answer,
        context_bundle,
        require_citations=True,
    )

    assert result.has_citations is False
    assert result.citations == []
    assert result.invalid_citations == []
    assert result.is_valid is False


