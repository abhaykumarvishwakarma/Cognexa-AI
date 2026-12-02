import re
from collections.abc import Sequence

from app.core.tokenizer import get_tokenizer
from app.integrations.vectorstores.pinecone import VectorSearchResult
from app.modules.generation.schemas import ContextBundle, ContextSource

TOKENIZER_NAME = "cl100k_base"

class ContextBuilder:
    """Build a token-limited, source-aware context from reranked chunks."""

    def __init__(
        self,
        max_tokens: int = 6000,
        max_chunks: int = 8,
    ) -> None:
        if max_tokens <= 0:
            raise ValueError("max_tokens must be greater than zero.")

        if max_chunks <= 0:
            raise ValueError("max_chunks must be greater than zero.")

        self.max_tokens = max_tokens
        self.max_chunks = max_chunks

    @staticmethod
    def _normalize_content(content: str) -> str:
        """Normalize whitespace for duplicate detection."""
        return re.sub(r"\s+", " ", content).strip()

    @staticmethod
    def _format_source(
        source_id: str,
        result: VectorSearchResult,
    ) -> str:
        """Format one source as evidence for the LLM."""
        metadata = [
            f"[{source_id}]",
            f"Document ID: {result.document_id}",
            f"Chunk: {result.chunk_index}",
        ]

        if result.page_number is not None:
            metadata.append(f"Page: {result.page_number}")

        metadata.append("Content:")
        metadata.append(result.content.strip())

        return "\n".join(metadata)

    def build(
        self,
        results: Sequence[VectorSearchResult],
    ) -> ContextBundle:
        """Build context while preserving reranked result order."""
        encoding = get_tokenizer(TOKENIZER_NAME)

        context_blocks: list[str] = []
        sources: list[ContextSource] = []
        seen_chunks: set[tuple[str, str]] = set()

        duplicate_chunks = 0
        budget_skipped_chunks = 0

        for result in results:
            if len(sources) >= self.max_chunks:
                break

            normalized_content = self._normalize_content(result.content)

            if not normalized_content:
                budget_skipped_chunks += 1
                continue

            duplicate_key = (result.document_id, normalized_content)

            if duplicate_key in seen_chunks:
                duplicate_chunks += 1
                continue

            seen_chunks.add(duplicate_key)

            source_id = f"S{len(sources) + 1}"

            block = self._format_source(source_id, result)
            candidate_blocks = [*context_blocks, block]
            candidate_context = "\n\n".join(candidate_blocks)

            candidate_token_count = len(encoding.encode(candidate_context))

            if candidate_token_count > self.max_tokens:
                budget_skipped_chunks += 1
                continue

            context_blocks.append(block)

            sources.append(
                ContextSource(
                    source_id=source_id,
                    document_id=result.document_id,
                    vector_id=result.vector_id,
                    chunk_index=result.chunk_index,
                    page_number=result.page_number,
                    content=result.content,
                    token_count=result.token_count,
                    retrieval_score=result.score,
                )
            )

        context_text = "\n\n".join(context_blocks)
        total_tokens = len(encoding.encode(context_text))

        return ContextBundle(
            context_text=context_text,
            sources=sources,
            total_tokens=total_tokens,
            duplicate_chunks=duplicate_chunks,
            budget_skipped_chunks=budget_skipped_chunks,
        )


