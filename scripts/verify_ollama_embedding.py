from app.integrations.embeddings.ollama import OllamaEmbeddingService


def main() -> None:
    service = OllamaEmbeddingService()

    print("Testing Qwen3 embedding integration...")

    # Test single document embedding
    document_vector = service.embed_text(
        "Cognexa AI is an enterprise document intelligence platform."
    )

    print(f"Single embedding dimensions: {len(document_vector)}")

    # Test batch document embeddings
    documents = [
        "How can I reset my password?",
        "I forgot my password. How can I recover it?",
        "How do I prepare vegetable soup?",
    ]

    document_vectors = service.embed_texts(documents)

    print(f"Batch embeddings returned: {len(document_vectors)}")
    print(
        "Batch dimensions:",
        [len(vector) for vector in document_vectors],
    )

    # Test instruction-aware query embedding
    query_vector = service.embed_query("How do I recover my password?")

    print(f"Query embedding dimensions: {len(query_vector)}")

    assert len(document_vector) == 1024
    assert len(document_vectors) == 3
    assert all(len(vector) == 1024 for vector in document_vectors)
    assert len(query_vector) == 1024

    print("\nAll Ollama embedding integration tests passed!")


if __name__ == "__main__":
    main()
