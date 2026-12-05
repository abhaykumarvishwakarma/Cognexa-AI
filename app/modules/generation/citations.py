import re

from app.modules.generation.schemas import (
    CitationReference,
    CitationValidationResult,
    ContextBundle,
)

CITATION_PATTERN = re.compile(r"\[(S\d+)\]")
_UNICODE_CITATION_PATTERN = re.compile(
    r"【(?P<lenticular>S\d+)】|［(?P<square>S\d+)］"
)


def _normalize_citation_brackets(answer: str) -> str:
    """Replace paired full-width citation brackets with ASCII brackets."""

    def replace(match: re.Match[str]) -> str:
        source_id = match.group("lenticular") or match.group("square")
        return f"[{source_id}]"

    return _UNICODE_CITATION_PATTERN.sub(replace, answer)


class CitationValidator:
    """Validate generated answer citations against supplied context sources."""

    def validate(
        self,
        answer: str,
        context: ContextBundle,
        require_citations: bool = False,
    ) -> CitationValidationResult:
        if not answer.strip():
            raise ValueError("Generated answer cannot be empty.")

        source_map = {
            source.source_id: source
            for source in context.sources
        }

        cited_source_ids = CITATION_PATTERN.findall(
            _normalize_citation_brackets(answer)
        )

        valid_citations: list[CitationReference] = []
        invalid_citations: list[str] = []
        seen_valid: set[str] = set()
        seen_invalid: set[str] = set()

        for source_id in cited_source_ids:
            source = source_map.get(source_id)

            if source is None:
                if source_id not in seen_invalid:
                    invalid_citations.append(source_id)
                    seen_invalid.add(source_id)

                continue

            if source_id in seen_valid:
                continue

            valid_citations.append(
                CitationReference(
                    source_id=source.source_id,
                    document_id=source.document_id,
                    vector_id=source.vector_id,
                    chunk_index=source.chunk_index,
                    page_number=source.page_number,
                )
            )

            seen_valid.add(source_id)

        has_citations = bool(cited_source_ids)

        is_valid = (
            not invalid_citations
            and (has_citations or not require_citations)
        )

        return CitationValidationResult(
            answer=answer,
            citations=valid_citations,
            invalid_citations=invalid_citations,
            has_citations=has_citations,
            is_valid=is_valid,
        )


