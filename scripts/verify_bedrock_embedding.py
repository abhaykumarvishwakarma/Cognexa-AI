import math

from app.core.config import settings
from app.integrations.embeddings.bedrock import BedrockEmbeddingService


def main() -> None:
    print("Testing Amazon Bedrock connectivity...")
    print(f"AWS Region: {settings.aws_region}")
    print(f"Model: {settings.bedrock_embedding_model_id}")

    service = BedrockEmbeddingService()

    vector = service.embed_text(
        "Cognexa AI is an enterprise document intelligence platform."
    )

    assert len(vector) == settings.bedrock_embedding_dimensions
    assert all(math.isfinite(value) for value in vector)

    print("\nBedrock connection successful!")
    print(f"Embedding dimensions: {len(vector)}")
    print(f"Vector values validated: {len(vector)}")


if __name__ == "__main__":
    main()
