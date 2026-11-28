from app.integrations.embeddings.factory import create_embedding_provider


def main() -> None:
    provider = create_embedding_provider()

    print(f"Selected provider: {type(provider).__name__}")
    print(f"Embedding dimensions: {provider.dimensions}")

    vector = provider.embed_texts(
        ["Cognexa AI is an enterprise document intelligence platform."]
    )[0]

    print(f"Generated vector dimensions: {len(vector)}")

    assert len(vector) == provider.dimensions

    print("Embedding provider verification passed!")


if __name__ == "__main__":
    main()