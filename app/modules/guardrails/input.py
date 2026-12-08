
from pydantic import ValidationError

from app.modules.generation.schemas import GenerationRequest


class InputGuardrail:
    """Validate and normalize generation inputs."""

    def validate(
        self,
        *,
        question: str,
        top_k: int,
        max_tokens: int,
        temperature: float,
    ) -> GenerationRequest:
        try:
            return GenerationRequest(
                question=question,
                top_k=top_k,
                max_tokens=max_tokens,
                temperature=temperature,
            )
        except ValidationError as exc:
            if not question.strip():
                raise ValueError("Question cannot be empty.") from exc

            errors = exc.errors()
            first_error = errors[0]
            field = first_error["loc"][0]
            error_type = first_error["type"]

            if field == "question":
                if error_type == "string_too_short":
                    raise ValueError("Question cannot be empty.") from exc
                if error_type == "string_too_long":
                    raise ValueError(
                        "Question cannot exceed 4000 characters."
                    ) from exc

            if field == "top_k":
                raise ValueError(
                    "top_k must be between 1 and 100."
                ) from exc

            if field == "max_tokens":
                raise ValueError(
                    "max_tokens must be between 1 and 4096."
                ) from exc

            if field == "temperature":
                raise ValueError(
                    "temperature must be between 0 and 2."
                ) from exc

            raise ValueError("Invalid generation input.") from exc
