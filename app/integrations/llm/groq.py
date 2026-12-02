from openai import OpenAI, OpenAIError

from app.core.config import settings


class LLMProviderError(Exception):
    """Raised when an LLM provider operation fails."""


class LLMConfigurationError(LLMProviderError):
    """Raised when LLM provider configuration is invalid."""


class GroqLLMService:
    """Groq implementation of the LLMProvider interface."""

    def __init__(self, client: OpenAI | None = None) -> None:
        if client is not None:
            self.client = client
        else:
            if settings.groq_api_key is None:
                raise LLMConfigurationError("Groq API key is not configured.")

            self.client = OpenAI(
                api_key=settings.groq_api_key.get_secret_value(),
                base_url=settings.groq_base_url,
                timeout=60.0,
                max_retries=2,
            )

        self.model = settings.groq_model

    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        max_tokens: int = 2048,
        temperature: float = 0.2,
    ) -> str:
        if not system_prompt.strip():
            raise ValueError("System prompt cannot be empty.")

        if not user_prompt.strip():
            raise ValueError("User prompt cannot be empty.")

        if max_tokens <= 0:
            raise ValueError("max_tokens must be greater than zero.")

        if not 0.0 <= temperature <= 2.0:
            raise ValueError("temperature must be between 0 and 2.")

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                max_completion_tokens=max_tokens,
                temperature=temperature,
            )

            if not response.choices:
                raise LLMProviderError("Groq returned no completion choices.")

            content = response.choices[0].message.content

            if not content or not content.strip():
                raise LLMProviderError("Groq returned an empty response.")

            return content.strip()

        except OpenAIError as exc:
            raise LLMProviderError("Groq generation request failed.") from exc

