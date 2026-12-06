from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_NAME: str = "Cognexa AI"
    APP_VERSION: str = "0.1.0"
    ENVIRONMENT: str = "development"
    API_V1_PREFIX: str = "/api/v1"

    database_url: str = Field(validation_alias="DATABASE_URL")

    jwt_secret_key: str
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30

    # aws_region: str = "ap-south-1"
    aws_region: str = "eu-north-1"
    s3_bucket_name: str | None = None
    aws_access_key_id: str | None = None
    aws_secret_access_key: str | None = None

    sqs_ingestion_queue_url: str | None = None
    sqs_ingestion_dlq_url: str | None = None
    sqs_visibility_timeout_seconds: int = 300
    sqs_wait_time_seconds: int = 20
    sqs_max_messages: int = 5

    bedrock_api_key: SecretStr | None = None
    bedrock_embedding_model_id: str = "amazon.titan-embed-text-v2:0"
    bedrock_embedding_dimensions: int = 1024
    bedrock_llm_model_id: str | None = None

    embedding_provider: Literal["ollama", "bedrock"] = "ollama"

    ollama_base_url: str = "http://localhost:11434"
    ollama_embedding_model: str = "qwen3-embedding:0.6b"
    ollama_embedding_timeout_seconds: int = 120

    pinecone_api_key: SecretStr | None = None
    pinecone_index_name: str = "cognexa-documents"
    pinecone_cloud: str = "aws"
    pinecone_region: str = "us-east-1"
    pinecone_namespace: str = "cognexa"

    retrieval_min_relevance_score: float = Field(default=0.68, ge=0.0, le=1.0)

    # Registration control
    registration_enabled: bool = True

    # Login rate limiting
    login_rate_limit_attempts: int = 5
    login_rate_limit_window_minutes: int = 15

    # Trusted proxy configuration
    trusted_proxies: list[str] | None = None

    llm_provider: Literal["groq", "ollama", "bedrock"] = "ollama"

    groq_api_key: SecretStr | None = None
    groq_base_url: str = "https://api.groq.com/openai/v1"
    groq_model: str = "openai/gpt-oss-120b"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]


settings = get_settings()  # type: ignore[call-arg]
