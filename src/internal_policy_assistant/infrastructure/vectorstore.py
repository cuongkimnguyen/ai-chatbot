from __future__ import annotations

import contextlib
from typing import Any

from internal_policy_assistant.domain.models import Chunk, RetrievedChunk


class ChromaVectorStore:
    def __init__(
        self,
        collection_name: str,
        mode: str = "http",
        host: str = "localhost",
        port: int = 8000,
        persist_directory: str = "./.chroma",
    ) -> None:
        self.collection_name = collection_name
        self.mode = mode

        try:
            import chromadb
            from chromadb.api.models.Collection import Collection
        except ImportError as exc:
            raise ImportError(
                "chromadb package is required. Install with: pip install -e '.[dev]'"
            ) from exc

        self._collection_type = Collection
        if mode == "http":
            client = chromadb.HttpClient(host=host, port=port)
        elif mode == "persistent":
            client = chromadb.PersistentClient(path=persist_directory)
        else:
            raise ValueError("mode must be 'http' or 'persistent'")

        self.client = client
        self.collection: Any = client.get_or_create_collection(name=collection_name)

    def reset_collection(self) -> None:
        with contextlib.suppress(Exception):
            self.client.delete_collection(self.collection_name)
        self.collection = self.client.get_or_create_collection(name=self.collection_name)

    def upsert_chunks(self, chunks: list[Chunk], embeddings: list[list[float]]) -> None:
        if len(chunks) != len(embeddings):
            raise ValueError("chunks and embeddings length mismatch")

        self.collection.upsert(
            ids=[chunk.chunk_id for chunk in chunks],
            documents=[chunk.text for chunk in chunks],
            metadatas=[self._safe_metadata(chunk) for chunk in chunks],
            embeddings=embeddings,
        )

    def query(self, query_embedding: list[float], top_k: int = 3) -> list[RetrievedChunk]:
        result = self.collection.query(
            query_embeddings=[query_embedding],
            n_results=top_k,
            include=["documents", "metadatas", "distances"],
        )

        documents = result.get("documents", [[]])[0]
        metadatas = result.get("metadatas", [[]])[0]
        distances = result.get("distances", [[]])[0]
        ids = result.get("ids", [[]])[0]

        retrieved: list[RetrievedChunk] = []
        for chunk_id, text, metadata, distance in zip(
            ids, documents, metadatas, distances, strict=False
        ):
            retrieved.append(
                RetrievedChunk(
                    chunk_id=chunk_id,
                    text=text,
                    metadata=metadata or {},
                    score=float(distance),
                )
            )
        return retrieved

    @staticmethod
    def _safe_metadata(chunk: Chunk) -> dict[str, Any]:
        # Base fields always present
        meta: dict[str, Any] = {
            "doc_id": chunk.doc_id,
            "file_name": chunk.file_name,
            "source_path": chunk.source_path,
            "chunk_index": chunk.metadata.get("chunk_index", ""),
        }
        # Pass through any policy/section fields stored in chunk.metadata.
        # These are populated during ingest when the document has structured metadata.
        for key in (
            "policy_id",
            "section_id",
            "heading",
            "title",
            "version",
            "effective_date",
            "status",
            "owner",
        ):
            if key in chunk.metadata:
                meta[key] = chunk.metadata[key]
        return meta
