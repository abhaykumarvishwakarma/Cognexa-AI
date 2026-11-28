import hashlib
import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from pinecone import DenseVectorQuery, Pinecone

from app.core.config import settings
from app.integrations.embeddings.factory import create_embedding_provider
from app.modules.ingestion.embedding import EmbeddedChunk

VECTOR_FIELD_NAME = "embedding"


class PineconeVectorStoreError(Exception):
    """Raised when a Pinecone vector-store operation fails."""


class PineconeConfigurationError(PineconeVectorStoreError):
    """Raised when the existing Pinecone index has incompatible settings."""


@dataclass(frozen=True, slots=True)
class VectorSearchResult:
    """A document chunk returned by Pinecone similarity search."""

    vector_id: str
    document_id: str
    chunk_index: int
    page_number: int | None
    content: str
    token_count: int
    score: float


class PineconeVectorStore:
    """Pinecone adapter for Cognexa AI document embeddings."""

    def __init__(self, client: Any | None = None) -> None:
        self._client = client

        if self._client is None:
            api_key = settings.pinecone_api_key
            if api_key is None:
                raise PineconeVectorStoreError("Pinecone API key is not configured.")

            self._client = Pinecone(api_key=api_key.get_secret_value())

        self._index: Any | None = None
        self._index_name = settings.pinecone_index_name

        self._embedding_provider = create_embedding_provider()
        self._dimension = self._embedding_provider.dimensions

        model_identifier = (
            settings.ollama_embedding_model
            if settings.embedding_provider == "ollama"
            else settings.bedrock_embedding_model_id
        )

        model_fingerprint = hashlib.sha256(model_identifier.encode("utf-8")).hexdigest()[:8]

        self._namespace = (
            f"{settings.pinecone_namespace}-{settings.embedding_provider}-{model_fingerprint}"
        )

    def ensure_index(self) -> None:
        """Create the index if needed and validate its configuration."""
        try:
            client = self._get_client()

            existing_names = {index.name for index in client.indexes.list()}

            if self._index_name not in existing_names:
                client.indexes.create(
                    name=self._index_name,
                    schema={
                        "fields": {
                            VECTOR_FIELD_NAME: {
                                "type": "dense_vector",
                                "dimension": self._dimension,
                                "metric": "cosine",
                            }
                        }
                    },
                    deployment={
                        "deployment_type": "managed",
                        "cloud": settings.pinecone_cloud,
                        "region": settings.pinecone_region,
                    },
                    timeout=120,
                )

            description = client.indexes.describe(self._index_name)
            self._validate_index_configuration(description)
            self._index = client.index(self._index_name)

        except PineconeVectorStoreError:
            raise
        except Exception as exc:
            raise PineconeVectorStoreError("Failed to initialize the Pinecone index.") from exc

    def _get_client(self) -> Any:
        """Return the initialized Pinecone client."""
        if self._client is None:
            raise PineconeVectorStoreError("Pinecone client is not initialized.")

        return self._client

    def _validate_index_configuration(self, description: Any) -> None:
        """Prevent accidentally using an incompatible existing index."""
        schema = getattr(description, "schema", None)
        fields = getattr(schema, "fields", {}) if schema else {}
        vector_field = fields.get(VECTOR_FIELD_NAME)

        if vector_field is None:
            raise PineconeConfigurationError(f"Index must contain a '{VECTOR_FIELD_NAME}' field.")

        actual_dimension = getattr(vector_field, "dimension", None)
        actual_metric = getattr(vector_field, "metric", None)

        if actual_dimension != self._dimension:
            raise PineconeConfigurationError(
                f"Index dimension is {actual_dimension}; expected {self._dimension}."
            )

        if actual_metric != "cosine":
            raise PineconeConfigurationError(
                f"Index metric is '{actual_metric}'; expected 'cosine'."
            )

        deployment = getattr(description, "deployment", None)
        actual_cloud = getattr(deployment, "cloud", None)
        actual_region = getattr(deployment, "region", None)

        if actual_cloud != settings.pinecone_cloud:
            raise PineconeConfigurationError(
                f"Index cloud is '{actual_cloud}'; expected '{settings.pinecone_cloud}'."
            )

        if actual_region != settings.pinecone_region:
            raise PineconeConfigurationError(
                f"Index region is '{actual_region}'; expected '{settings.pinecone_region}'."
            )

    def _get_index(self) -> Any:
        """Return the index handle, initializing it when necessary."""
        if self._index is None:
            self.ensure_index()

        if self._index is None:
            raise PineconeVectorStoreError("Pinecone index is not initialized.")

        return self._index

    def upsert_chunks(
        self,
        chunks: Sequence[EmbeddedChunk],
    ) -> int:
        """Store embedded document chunks in Pinecone."""
        if not chunks:
            return 0

        documents: list[dict[str, Any]] = []

        for chunk in chunks:
            if len(chunk.embedding) != self._dimension:
                raise ValueError(
                    f"Chunk {chunk.chunk_index} has "
                    f"{len(chunk.embedding)} dimensions; "
                    f"expected {self._dimension}."
                )

            if not all(math.isfinite(value) for value in chunk.embedding):
                raise ValueError(f"Chunk {chunk.chunk_index} contains non-finite embedding values.")

            vector_id = f"{chunk.document_id}:{chunk.chunk_index}"

            document: dict[str, Any] = {
                "_id": vector_id,
                VECTOR_FIELD_NAME: chunk.embedding,
                "document_id": str(chunk.document_id),
                "chunk_index": chunk.chunk_index,
                "content": chunk.content,
                "token_count": chunk.token_count,
            }

            if chunk.page_number is not None:
                document["page_number"] = chunk.page_number

            documents.append(document)

        try:
            index = self._get_index()
            index.documents.upsert(
                namespace=self._namespace,
                documents=documents,
            )
            return len(documents)

        except Exception as exc:
            raise PineconeVectorStoreError(
                "Failed to upsert document chunks into Pinecone."
            ) from exc

    def search(
        self,
        query_embedding: Sequence[float],
        allowed_document_ids: Sequence[str],
        top_k: int = 5,
    ) -> list[VectorSearchResult]:
        """Search only within document IDs authorized by PostgreSQL."""
        if not allowed_document_ids:
            return []

        if len(query_embedding) != self._dimension:
            raise ValueError(
                f"Query embedding has {len(query_embedding)} dimensions; "
                f"expected {self._dimension}."
            )

        if not all(math.isfinite(value) for value in query_embedding):
            raise ValueError("Query embedding contains non-finite values.")

        if not 1 <= top_k <= 1000:
            raise ValueError("top_k must be between 1 and 1000.")

        document_filter = {"document_id": {"$in": list(dict.fromkeys(allowed_document_ids))}}

        try:
            index = self._get_index()
            response = index.documents.search(
                namespace=self._namespace,
                top_k=top_k,
                score_by=[
                    DenseVectorQuery(
                        field=VECTOR_FIELD_NAME,
                        values=list(query_embedding),
                    )
                ],
                filter=document_filter,
                include_fields=[
                    "document_id",
                    "chunk_index",
                    "page_number",
                    "content",
                    "token_count",
                ],
            )

            results: list[VectorSearchResult] = []

            for match in response.matches:
                results.append(
                    VectorSearchResult(
                        vector_id=match.id,
                        document_id=match.document_id,
                        chunk_index=match.chunk_index,
                        page_number=getattr(match, "page_number", None),
                        content=match.content,
                        token_count=match.token_count,
                        score=match.score,
                    )
                )

            return results

        except Exception as exc:
            raise PineconeVectorStoreError("Failed to search document chunks in Pinecone.") from exc

    def delete_document(self, document_id: str) -> int | None:
        """Delete all indexed chunks belonging to one document."""
        try:
            index = self._get_index()
            response = index.documents.delete(
                namespace=self._namespace,
                filter={"document_id": {"$eq": str(document_id)}},
            )

            matched_records = response.matched_records

            if isinstance(matched_records, int) and not isinstance(matched_records, bool):
                return matched_records

            return None

        except Exception as exc:
            raise PineconeVectorStoreError(
                f"Failed to delete vectors for document {document_id}."
            ) from exc

    def delete_stale_chunks(
        self,
        document_id: str,
        first_stale_chunk_index: int,
    ) -> None:
        """Delete chunks beyond the latest successfully indexed chunk range."""
        if first_stale_chunk_index < 0:
            raise ValueError("Chunk index cannot be negative.")

        try:
            index = self._get_index()

            index.documents.delete(
                namespace=self._namespace,
                filter={
                    "document_id": {"$eq": str(document_id)},
                    "chunk_index": {"$gte": first_stale_chunk_index},
                },
            )

        except Exception as exc:
            raise PineconeVectorStoreError(
                f"Failed to delete stale chunks for document {document_id}."
            ) from exc
