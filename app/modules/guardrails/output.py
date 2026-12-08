from app.modules.generation.citations import CitationValidator
from app.modules.generation.schemas import (
    CitationValidationResult,
    ContextBundle,
)


class OutputGuardrail:
    """Validate generated LLM output before it is returned to the caller."""

    def __init__(
        self,
        citation_validator: CitationValidator | None = None,
    ) -> None:
        self.citation_validator = (
            citation_validator or CitationValidator()
        )

    def validate(
        self,
        answer: str,
        context: ContextBundle,
    ) -> CitationValidationResult:
        """Validate answer content and its citations."""

        return self.citation_validator.validate(
            answer=answer,
            context=context,
            require_citations=True,
        )


    