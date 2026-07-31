from codebase.backend.database import init_db
from codebase.backend.ingestion import seed_demo_documents


if __name__ == "__main__":
    init_db()
    documents = seed_demo_documents()
    for document in documents:
        print(
            f"{document['file_name']}: {document['page_count']} pages, "
            f"{document['indexed_chunks']} chunks, {document['index_status']}"
        )

