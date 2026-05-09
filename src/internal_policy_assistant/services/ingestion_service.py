from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from internal_policy_assistant.domain.models import Chunk, LoadedDocument
from internal_policy_assistant.infrastructure.chunking import TextChunker
from internal_policy_assistant.infrastructure.embeddings import EmbeddingProvider
from internal_policy_assistant.infrastructure.loaders import DocumentLoader
from internal_policy_assistant.infrastructure.vectorstore import ChromaVectorStore


@dataclass(slots=True)
class IngestionResult:
    document_count: int
    chunk_count: int


class IngestionService:
    def __init__(
        self,
        loader: DocumentLoader,
        chunker: TextChunker,
        embedding_provider: EmbeddingProvider,
        vectorstore: ChromaVectorStore,
    ) -> None:
        self.loader = loader
        self.chunker = chunker
        self.embedding_provider = embedding_provider
        self.vectorstore = vectorstore

    def ingest_directory(self, data_dir: Path) -> IngestionResult:
        documents: list[LoadedDocument] = self.loader.load_directory(data_dir)
        chunks: list[Chunk] = self.chunker.chunk_documents(documents)
        embeddings = self.embedding_provider.embed_documents([chunk.text for chunk in chunks])

        if chunks:
            self.vectorstore.upsert_chunks(chunks, embeddings)

        return IngestionResult(document_count=len(documents), chunk_count=len(chunks))
