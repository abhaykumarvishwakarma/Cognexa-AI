from time import sleep
from uuid import uuid4

from app.core.config import settings
from app.integrations.embeddings.bedrock import BedrockEmbeddingService
from app.integrations.vectorstores.pinecone import PineconeVectorStore
from app.modules.ingestion.embedding import EmbeddedChunk


def main() -> None:
    print("Initializing Cognexa AI Pinecone integration...")

    vector_store = PineconeVectorStore()

    # 1. Create the index or connect to the existing index.
    vector_store.ensure_index()
    print(f"Index ready: {settings.pinecone_index_name}")
    print(f"Dimension: {settings.bedrock_embedding_dimensions}")
    print("Metric: cosine")

    # 2. Generate a real embedding using Amazon Bedrock.
    sample_text = (
        "Cognexa AI is an enterprise document intelligence "
        "platform that provides secure document search."
    )

    embedding_service = BedrockEmbeddingService()
    embedding = embedding_service.embed_text(sample_text)

    print(f"\nBedrock embedding generated: {len(embedding)} dimensions")

    # Use a unique document ID so this test cannot overwrite real data.
    test_document_id = uuid4()

    chunk = EmbeddedChunk(
        document_id=test_document_id,
        chunk_index=0,
        page_number=1,
        content=sample_text,
        token_count=len(sample_text.split()),
        embedding=embedding,
    )

    # 3. Upsert the embedded chunk.
    upserted_count = vector_store.upsert_chunks([chunk])
    print(f"Chunks submitted for upsert: {upserted_count}")

    # 4. Search for the chunk. Pinecone writes are asynchronous.
    print("\nWaiting for the vector to become searchable...")

    results = []

    for _attempt in range(15):
        results = vector_store.search(
            query_embedding=embedding,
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

    # 5. Delete only this test document's vectors.
    deleted_count = vector_store.delete_document(str(test_document_id))
    print(f"\nDelete request accepted. Matched records: {deleted_count}")

    # Deletion is also asynchronous; verify eventual removal.
    for _attempt in range(15):
        remaining_results = vector_store.search(
            query_embedding=embedding,
            allowed_document_ids=[str(test_document_id)],
            top_k=1,
        )

        if not remaining_results:
            print("Test vector deletion verified!")
            break

        sleep(1)
    else:
        raise RuntimeError(
            "The test vector is still searchable after the deletion wait."
        )

    print("\nPinecone integration verification successful!")


if __name__ == "__main__":
    main()
