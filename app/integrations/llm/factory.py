from app.core.config import settings
from app.integrations.llm.base import LLMProvider
from app.integrations.llm.groq import (
    GroqLLMService,
    LLMConfigurationError,
)


def create_llm_provider() -> LLMProvider:
    """Create the configured LLM provider."""

    if settings.llm_provider == "groq":
        return GroqLLMService()

    raise LLMConfigurationError(
        f"LLM provider '{settings.llm_provider}' is not implemented yet."
    )
