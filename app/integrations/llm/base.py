from typing import Protocol


class LLMProvider(Protocol):
    """Provider-independent interface for language model generation."""

    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        max_tokens: int = 2048,
        temperature: float = 0.2,
    ) -> str:
        """Generate a text response from the language model."""
        ...
