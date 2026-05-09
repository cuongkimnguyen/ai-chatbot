from __future__ import annotations

from internal_policy_assistant.domain.models import Chunk, LoadedDocument


class TextChunker:
    def __init__(self, chunk_size: int = 700, chunk_overlap: int = 100) -> None:
        if chunk_size <= 0:
            raise ValueError("chunk_size must be > 0")
        if chunk_overlap < 0:
            raise ValueError("chunk_overlap must be >= 0")
        if chunk_overlap >= chunk_size:
            raise ValueError("chunk_overlap must be smaller than chunk_size")

        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap

    def chunk_documents(self, documents: list[LoadedDocument]) -> list[Chunk]:
        all_chunks: list[Chunk] = []
        for doc in documents:
            all_chunks.extend(self.chunk_document(doc))
        return all_chunks

    def chunk_document(self, document: LoadedDocument) -> list[Chunk]:
        text = self._normalize(document.content)
        if not text:
            return []

        chunks: list[Chunk] = []
        start = 0
        index = 0
        step = self.chunk_size - self.chunk_overlap

        while start < len(text):
            end = min(start + self.chunk_size, len(text))
            chunk_text = text[start:end].strip()

            if chunk_text:
                chunks.append(
                    Chunk(
                        chunk_id=f"{document.doc_id}#chunk-{index}",
                        doc_id=document.doc_id,
                        file_name=document.file_name,
                        source_path=document.source_path,
                        text=chunk_text,
                        metadata={
                            "doc_id": document.doc_id,
                            "file_name": document.file_name,
                            "source_path": document.source_path,
                            "chunk_index": str(index),
                        },
                    )
                )
                index += 1

            if end >= len(text):
                break
            start += step

        return chunks

    @staticmethod
    def _normalize(text: str) -> str:
        lines = [line.rstrip() for line in text.splitlines()]
        return "\n".join(lines).strip()
