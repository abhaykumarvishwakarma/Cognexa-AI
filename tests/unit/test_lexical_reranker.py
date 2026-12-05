from uuid import uuid4

import pytest

from app.integrations.reranker.lexical import LexicalReranker
from app.integrations.vectorstores.pinecone import VectorSearchResult


def build_result(
    vector_id: str,
    content: str,
    score: float,
) -> VectorSearchResult:
    return VectorSearchResult(
        vector_id=vector_id,
        document_id=str(uuid4()),
        chunk_index=0,
        page_number=1,
        content=content,
        token_count=10,
        score=score,
    )


def test_rerank_orders_by_combined_score() -> None:
    reranker = LexicalReranker()
    lexical_match = build_result("lexical", "annual leave policy", 0.6)
    semantic_match = build_result("semantic", "unrelated content", 0.8)
    weak_match = build_result("weak", "annual leave", 0.2)

    results = reranker.rerank(
        "annual leave",
        [weak_match, semantic_match, lexical_match],
    )

    assert results == [lexical_match, semantic_match, weak_match]


def test_rerank_filters_results_below_min_score() -> None:
    reranker = LexicalReranker()
    relevant = build_result("relevant", "annual leave policy", 0.6)
    borderline = build_result("borderline", "annual leave", 0.2)
    irrelevant = build_result("irrelevant", "unrelated content", 0.0)

    results = reranker.rerank(
        "annual leave",
        [irrelevant, borderline, relevant],
        min_score=0.7,
    )

    assert results == [relevant]


def test_rerank_keeps_results_at_min_score() -> None:
    reranker = LexicalReranker()
    result = build_result("boundary", "annual leave", 0.2)
    combined_score = 0.8 * 0.6 + 0.2 * 1.0

    results = reranker.rerank(
        "annual leave",
        [result],
        min_score=combined_score,
    )

    assert results == [result]


def test_rerank_without_min_score_keeps_all_results() -> None:
    reranker = LexicalReranker()
    relevant = build_result("relevant", "annual leave policy", 0.6)
    irrelevant = build_result("irrelevant", "unrelated content", 0.0)

    results = reranker.rerank(
        "annual leave",
        [irrelevant, relevant],
    )

    assert results == [relevant, irrelevant]


def test_rerank_rejects_empty_query() -> None:
    reranker = LexicalReranker()
    result = build_result("result", "annual leave policy", 0.6)

    with pytest.raises(ValueError, match="Search query cannot be empty"):
        reranker.rerank("   ", [result])


def test_rerank_returns_empty_for_empty_results() -> None:
    reranker = LexicalReranker()

    assert reranker.rerank("annual leave", []) == []


@pytest.mark.parametrize("min_score", [-0.1, 1.1])
def test_rerank_rejects_invalid_min_score(min_score: float) -> None:
    reranker = LexicalReranker()
    result = build_result("result", "annual leave policy", 0.6)

    with pytest.raises(ValueError, match="min_score must be between 0 and 1"):
        reranker.rerank("annual leave", [result], min_score=min_score)


def test_rerank_normalizes_cosine_scores() -> None:
    reranker = LexicalReranker()
    high = build_result("high", "policy", 1.0)
    middle = build_result("middle", "policy", 0.0)
    low = build_result("low", "policy", -1.0)

    results = reranker.rerank("unrelated", [low, high, middle])

    assert results == [high, middle, low]
