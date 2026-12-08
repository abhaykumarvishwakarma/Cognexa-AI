from unittest.mock import Mock

import pytest

from app.modules.generation.schemas import (
    CitationValidationResult,
)
from app.modules.guardrails.output import OutputGuardrail


def test_output_guardrail_requires_citations() -> None:
    citation_validator = Mock()
    expected_result = Mock(spec=CitationValidationResult)
    citation_validator.validate.return_value = expected_result

    guardrail = OutputGuardrail(
        citation_validator=citation_validator,
    )

    answer = "Employees receive annual leave [S1]."
    context = Mock()

    result = guardrail.validate(
        answer=answer,
        context=context,
    )

    citation_validator.validate.assert_called_once_with(
        answer=answer,
        context=context,
        require_citations=True,
    )
    assert result is expected_result


def test_output_guardrail_rejects_empty_answer() -> None:
    guardrail = OutputGuardrail()

    with pytest.raises(
        ValueError,
        match="Generated answer cannot be empty.",
    ):
        guardrail.validate(
            answer="   ",
            context=Mock(),
        )
        