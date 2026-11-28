from time import sleep
from uuid import uuid4

from app.core.config import settings
from app.integrations.embeddings.factory import create_embedding_provider
from app.integrations.vectorstores.pinecone import PineconeVectorStore
from app.modules.ingestion.embedding import EmbeddedChunk


def main() -> None:
    print("Initializing Cognexa AI Pinecone integration...")

    embedding_service = create_embedding_provider()
    vector_store = PineconeVectorStore()

    vector_store.ensure_index()

    print(f"Index ready: {settings.pinecone_index_name}")
    print(f"Provider: {settings.embedding_provider}")
    print(f"Dimension: {embedding_service.dimensions}")
    print("Metric: cosine")

    sample_text = (
        "Cognexa AI is an enterprise document intelligence "
        "platform that provides secure document search."
    )

    # Generate document embedding.
    document_embedding = embedding_service.embed_texts([sample_text])[0]

    # Generate an instruction-aware search query embedding.
    query_embedding = embedding_service.embed_query("What is Cognexa AI and what does it do?")

    print(f"\nDocument embedding generated: {len(document_embedding)} dimensions")
    print(f"Query embedding generated: {len(query_embedding)} dimensions")

    test_document_id = uuid4()

    chunk = EmbeddedChunk(
        document_id=test_document_id,
        chunk_index=0,
        page_number=1,
        content=sample_text,
        token_count=len(sample_text.split()),
        embedding=document_embedding,
    )

    # Upsert.
    upserted_count = vector_store.upsert_chunks([chunk])
    print(f"Chunks submitted for upsert: {upserted_count}")

    # Search.
    print("\nWaiting for the vector to become searchable...")

    results = []

    for _attempt in range(30):
        results = vector_store.search(
            query_embedding=query_embedding,
            allowed_document_ids=[str(test_document_id)],
            top_k=1,
        )

        if results:
            break

        sleep(1)

    if not results:
        raise RuntimeError("The test vector was not found after upsert.")

    result = results[0]

    if result.document_id != str(test_document_id):
        raise RuntimeError("Retrieved document ID does not match.")

    print("Similarity search successful!")
    print(f"Retrieved document ID: {result.document_id}")
    print(f"Similarity score: {result.score:.4f}")
    print(f"Retrieved content: {result.content}")

    # Delete only this test document.
    deleted_count = vector_store.delete_document(str(test_document_id))

    print(f"\nDelete request accepted. Matched records: {deleted_count}")

    # Verify deletion.
    for _attempt in range(30):
        remaining_results = vector_store.search(
            query_embedding=query_embedding,
            allowed_document_ids=[str(test_document_id)],
            top_k=1,
        )

        if not remaining_results:
            print("Test vector deletion verified!")
            break

        sleep(1)
    else:
        raise RuntimeError("The test vector is still searchable after deletion.")

    print("\nPinecone integration verification successful!")


if __name__ == "__main__":
    main()
