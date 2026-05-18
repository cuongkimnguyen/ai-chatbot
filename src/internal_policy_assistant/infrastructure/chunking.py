from __future__ import annotations

from internal_policy_assistant.domain.models import Chunk, LoadedDocument


class TextChunker:
    """Split documents into overlapping text chunks with sentence-aware boundaries.

    Chunk boundaries are chosen to fall at paragraph or sentence endings rather
    than raw character positions.  This avoids cut-off sentences that degrade
    both keyword and vector search quality.

    Boundary preference order:
      1. Paragraph break (``\\n\\n``)
      2. Sentence ending (``. ``, ``? ``, ``! ``, or those followed by ``\\n``)
      3. Word boundary (space)
      4. Hard cut at ``chunk_size`` (fallback when text has no whitespace)
    """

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

        while start < len(text):
            # Ideal end: chunk_size chars from start
            ideal_end = min(start + self.chunk_size, len(text))

            # Find a clean break point near the ideal end
            end = self._find_break_point(text, ideal_end)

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

            # Start next chunk with overlap: step back by chunk_overlap from the break
            step = end - start - self.chunk_overlap
            start = start + max(step, 1)

        return chunks

    def _find_break_point(self, text: str, ideal_end: int) -> int:
        """Return the best character position to end a chunk near ``ideal_end``.

        Looks back up to 150 characters from ``ideal_end`` for a paragraph or
        sentence boundary.  Falls forward up to 50 characters if nothing is
        found looking back (handles dense text with no spaces).
        """
        if ideal_end >= len(text):
            return len(text)

        look_back = min(150, ideal_end)
        search_start = ideal_end - look_back
        segment = text[search_start:ideal_end]

        # 1. Paragraph boundary (highest preference)
        pos = segment.rfind("\n\n")
        if pos != -1:
            return search_start + pos + 2

        # 2. Sentence-final punctuation
        for sep in (".\n", "?\n", "!\n", ". ", "? ", "! "):
            pos = segment.rfind(sep)
            if pos != -1:
                return search_start + pos + len(sep)

        # 3. Word boundary
        pos = segment.rfind(" ")
        if pos != -1:
            return search_start + pos + 1

        # 4. Look forward for the next space (dense text / no-space languages)
        forward_limit = min(ideal_end + 50, len(text))
        forward = text[ideal_end:forward_limit]
        pos = forward.find(" ")
        if pos != -1:
            return ideal_end + pos + 1

        return ideal_end

    @staticmethod
    def _normalize(text: str) -> str:
        lines = [line.rstrip() for line in text.splitlines()]
        return "\n".join(lines).strip()
