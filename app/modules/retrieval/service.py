from uuid import UUID

from sqlalchemy.orm import Session

from app.db.models.user import User
from app.db.repositories.document_repository import DocumentRepository
from app.integrations.embeddings.base import EmbeddingProvider
from app.integrations.embeddings.factory import create_embedding_provider
from app.integrations.vectorstores.pinecone import (
    PineconeVectorStore,
    VectorSearchResult,
)
from app.modules.document_management.authorization import (
    DocumentAuthorizationService,
)


class RetrievalService:
    """Perform authorization-aware document retrieval."""

    def __init__(
        self,
        db: Session,
        embedding_provider: EmbeddingProvider | None = None,
        vector_store: PineconeVectorStore | None = None,
    ) -> None:
        self.repository = DocumentRepository(db)
        self.authorization = DocumentAuthorizationService(self.repository)

        self.embedding_provider = (
            embedding_provider if embedding_provider is not None else create_embedding_provider()
        )

        self.vector_store = vector_store if vector_store is not None else PineconeVectorStore()

    def _get_authorized_document_ids(self, user: User) -> list[UUID]:
        """Fetch all indexed document IDs accessible to the user."""
        if self.authorization.is_admin(user):
            return self.repository.list_all_indexed_ids()

        return self.repository.list_accessible_indexed_ids(user.id)

    def search(
        self,
        user: User,
        query: str,
        top_k: int = 5,
    ) -> list[VectorSearchResult]:
        """Search only documents the authenticated user is authorized to read."""

        normalized_query = query.strip()

        if not normalized_query:
            raise ValueError("Search query cannot be empty.")

        if not 1 <= top_k <= 1000:
            raise ValueError("top_k must be between 1 and 1000.")

        # Step 1: Fetch authorized, indexed document IDs from PostgreSQL.
        authorized_ids = self._get_authorized_document_ids(user)

        # Never perform an unfiltered vector search.
        if not authorized_ids:
            return []

        allowed_document_ids = [str(document_id) for document_id in authorized_ids]
        allowed_id_set = set(allowed_document_ids)

        # Step 2: Generate the query embedding.
        query_embedding = self.embedding_provider.embed_query(normalized_query)

        # Step 3: Search Pinecone with a mandatory document ID filter.
        results = self.vector_store.search(
            query_embedding=query_embedding,
            allowed_document_ids=allowed_document_ids,
            top_k=top_k,
        )

        # Step 4: Recheck current authorization after retrieval.
        # This also protects against unexpected results from the vector store.
        currently_authorized_ids = {
            str(document_id) for document_id in self._get_authorized_document_ids(user)
        }

        # Step 5: Return only results that remain authorized.
        return [
            result
            for result in results
            if result.document_id in allowed_id_set
            and result.document_id in currently_authorized_ids
        ]
