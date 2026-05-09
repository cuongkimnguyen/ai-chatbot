from __future__ import annotations

from internal_policy_assistant.config import get_settings
from internal_policy_assistant.infrastructure.chunking import TextChunker
from internal_policy_assistant.infrastructure.embeddings import OpenAIEmbeddingProvider
from internal_policy_assistant.infrastructure.loaders import DocumentLoader
from internal_policy_assistant.infrastructure.vectorstore import ChromaVectorStore
from internal_policy_assistant.services.ingestion_service import IngestionService


def main() -> None:
    settings = get_settings()

    embedder = OpenAIEmbeddingProvider(
        api_key=settings.openai_embedding_api_key or "",
        base_url=settings.openai_embedding_base_url,
        model=settings.openai_embedding_model,
    )
    vectorstore = ChromaVectorStore(
        collection_name=settings.chroma_collection,
        mode=settings.vectorstore_mode,
        host=settings.chroma_host,
        port=settings.chroma_port,
        persist_directory=settings.chroma_persist_dir,
    )
    service = IngestionService(
        loader=DocumentLoader(),
        chunker=TextChunker(settings.chunk_size, settings.chunk_overlap),
        embedding_provider=embedder,
        vectorstore=vectorstore,
    )

    result = service.ingest_directory(settings.data_dir)
    print(f"Loaded {result.document_count} documents")
    print(f"Created {result.chunk_count} chunks")
    print(f"Upserted {result.chunk_count} chunks into collection '{settings.chroma_collection}'")


if __name__ == "__main__":
    main()
