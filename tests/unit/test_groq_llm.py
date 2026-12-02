from unittest.mock import MagicMock, patch

import pytest
from openai import OpenAIError

from app.integrations.llm.groq import (
    GroqLLMService,
    LLMConfigurationError,
    LLMProviderError,
)


@pytest.fixture
def mock_client() -> MagicMock:
    client = MagicMock()
    return client


@pytest.fixture
def groq_service(mock_client: MagicMock) -> GroqLLMService:
    return GroqLLMService(client=mock_client)


def test_generate_returns_response(
    groq_service: GroqLLMService,
    mock_client: MagicMock,
) -> None:
    mock_response = MagicMock()
    mock_response.choices[0].message.content = "The answer is 42."
    mock_client.chat.completions.create.return_value = mock_response

    result = groq_service.generate(
        system_prompt="You are a helpful assistant.",
        user_prompt="What is the answer?",
    )

    assert result == "The answer is 42."
    mock_client.chat.completions.create.assert_called_once()


def test_generate_strips_response_whitespace(
    groq_service: GroqLLMService,
    mock_client: MagicMock,
) -> None:
    mock_response = MagicMock()
    mock_response.choices[0].message.content = "  Hello world.  "
    mock_client.chat.completions.create.return_value = mock_response

    result = groq_service.generate("System prompt", "User prompt")

    assert result == "Hello world."


def test_generate_rejects_empty_system_prompt(
    groq_service: GroqLLMService,
) -> None:
    with pytest.raises(ValueError, match="System prompt"):
        groq_service.generate("", "User prompt")


def test_generate_rejects_empty_user_prompt(
    groq_service: GroqLLMService,
) -> None:
    with pytest.raises(ValueError, match="User prompt"):
        groq_service.generate("System prompt", "  ")


def test_generate_rejects_invalid_max_tokens(
    groq_service: GroqLLMService,
) -> None:
    with pytest.raises(ValueError, match="max_tokens"):
        groq_service.generate("System prompt", "User prompt", max_tokens=0)


def test_generate_rejects_invalid_temperature(
    groq_service: GroqLLMService,
) -> None:
    with pytest.raises(ValueError, match="temperature"):
        groq_service.generate(
            "System prompt",
            "User prompt",
            temperature=2.5,
        )


def test_generate_handles_empty_choices(
    groq_service: GroqLLMService,
    mock_client: MagicMock,
) -> None:
    mock_response = MagicMock()
    mock_response.choices = []
    mock_client.chat.completions.create.return_value = mock_response

    with pytest.raises(LLMProviderError, match="no completion choices"):
        groq_service.generate("System prompt", "User prompt")


def test_generate_handles_empty_response(
    groq_service: GroqLLMService,
    mock_client: MagicMock,
) -> None:
    mock_response = MagicMock()
    mock_response.choices[0].message.content = " "
    mock_client.chat.completions.create.return_value = mock_response

    with pytest.raises(LLMProviderError, match="empty response"):
        groq_service.generate("System prompt", "User prompt")


def test_generate_wraps_api_errors(
    groq_service: GroqLLMService,
    mock_client: MagicMock,
) -> None:
    mock_client.chat.completions.create.side_effect = OpenAIError(
        "API request failed"
    )

    with pytest.raises(LLMProviderError, match="generation request failed"):
        groq_service.generate("System prompt", "User prompt")


def test_groq_requires_api_key_when_client_not_injected() -> None:
    with patch("app.integrations.llm.groq.settings") as mock_settings:
        mock_settings.groq_api_key = None

        with pytest.raises(LLMConfigurationError, match="API key"):
            GroqLLMService()
            