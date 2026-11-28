import json
import math
import os
from collections.abc import Sequence
from typing import Any

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from app.core.config import settings


class EmbeddingError(Exception):
    """Raised when an embedding cannot be generated."""


class BedrockEmbeddingService:
    """Generate text embeddings using Amazon Bedrock Titan."""

    @property
    def dimensions(self) -> int:
        """Return the configured embedding dimensions."""
        return self._dimensions

    def __init__(self, client: Any | None = None) -> None:
        self.model_id = settings.bedrock_embedding_model_id
        self._dimensions: int = settings.bedrock_embedding_dimensions

        if self.dimensions not in {256, 512, 1024}:
            raise ValueError("Titan Text Embeddings V2 dimensions must be 256, 512, or 1024.")

        if client is not None:
            self.client = client
            return

        if settings.bedrock_api_key:
            os.environ["AWS_BEARER_TOKEN_BEDROCK"] = settings.bedrock_api_key.get_secret_value()

        client_config = Config(
            connect_timeout=5,
            read_timeout=60,
            retries={
                "mode": "standard",
                "max_attempts": 4,
            },
        )

        self.client = boto3.client(
            service_name="bedrock-runtime",
            region_name=settings.aws_region,
            config=client_config,
        )

    def embed_text(self, text: str) -> list[float]:
        """Generate an embedding for a single text."""
        if not text.strip():
            raise ValueError("Embedding input cannot be empty.")

        request_body = {
            "inputText": text,
            "dimensions": self.dimensions,
            "normalize": True,
        }

        try:
            response = self.client.invoke_model(
                modelId=self.model_id,
                body=json.dumps(request_body),
                contentType="application/json",
                accept="application/json",
            )

            response_body = json.loads(response["body"].read())

        except ClientError as exc:
            error_code = exc.response.get("Error", {}).get("Code", "Unknown")
            request_id = exc.response.get("ResponseMetadata", {}).get("RequestId", "Unavailable")

            raise EmbeddingError(
                f"Bedrock embedding request failed: {error_code}. AWS Request ID: {request_id}"
            ) from exc

        except (BotoCoreError, json.JSONDecodeError, KeyError, TypeError) as exc:
            raise EmbeddingError("Unable to process the Bedrock embedding response.") from exc

        if not isinstance(response_body, dict):
            raise EmbeddingError("Invalid embedding response format.")

        embedding = response_body.get("embedding")

        if not isinstance(embedding, list):
            raise EmbeddingError("Bedrock response does not contain an embedding.")

        if len(embedding) != self.dimensions:
            raise EmbeddingError(
                f"Expected {self.dimensions} dimensions, received {len(embedding)}."
            )

        try:
            vector = [float(value) for value in embedding]
        except (TypeError, ValueError) as exc:
            raise EmbeddingError("Bedrock returned an invalid embedding vector.") from exc

        if not all(math.isfinite(value) for value in vector):
            raise EmbeddingError("Bedrock returned non-finite embedding values.")

        return vector

    def embed_texts(self, texts: Sequence[str]) -> list[list[float]]:
        """Generate embeddings for multiple texts, preserving input order."""
        return [self.embed_text(text) for text in texts]

    def embed_query(self, query: str) -> list[float]:
        """Generate an embedding for a search query."""
        return self.embed_text(query)
