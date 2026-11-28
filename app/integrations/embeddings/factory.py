from app.core.config import settings
from app.integrations.embeddings.base import EmbeddingProvider
from app.integrations.embeddings.bedrock import BedrockEmbeddingService
from app.integrations.embeddings.ollama import OllamaEmbeddingService


def create_embedding_provider() -> EmbeddingProvider:
    """Create the embedding provider configured for Cognexa AI."""

    if settings.embedding_provider == "ollama":
        return OllamaEmbeddingService()

    if settings.embedding_provider == "bedrock":
        return BedrockEmbeddingService()

    raise ValueError(f"Unsupported embedding provider: {settings.embedding_provider}")
