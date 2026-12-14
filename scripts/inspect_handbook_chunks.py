from app.integrations.vectorstores.pinecone import PineconeVectorStore

DOCUMENT_ID = "f12e61f3-8294-46f1-a7c7-61418b137078"


def main() -> None:
    store = PineconeVectorStore()
    index = store._get_index()
    namespace = store._namespace

    print(f"Index: {store._index_name}")
    print(f"Namespace: {namespace}")
    print(f"Document ID: {DOCUMENT_ID}")

    pagination_token = None
    all_chunks = []

    while True:
        response = index.documents.fetch(
            namespace=namespace,
            filter={"document_id": {"$eq": DOCUMENT_ID}},
            include_fields=[
                "document_id",
                "chunk_index",
                "content",
                "token_count",
                "page_number",
            ],
            limit=100,
            pagination_token=pagination_token,
        )

        for document_id, document in response.documents.items():
            all_chunks.append((document_id, document))

        pagination = response.pagination
        if pagination is None or pagination.next is None:
            break

        pagination_token = pagination.next

    all_chunks.sort(key=lambda item: item[1].chunk_index)

    print(f"\nTotal chunks retrieved: {len(all_chunks)}")

    for document_id, chunk in all_chunks:
        print("\n" + "=" * 80)
        print(f"Vector ID: {document_id}")
        print(f"Chunk index: {chunk.chunk_index}")
        print(f"Page number: {getattr(chunk, 'page_number', None)}")
        print(f"Token count: {chunk.token_count}")
        print(f"Content:\n{chunk.content}")

    print("\nInspection completed. No records were modified.")


if __name__ == "__main__":
    main()
