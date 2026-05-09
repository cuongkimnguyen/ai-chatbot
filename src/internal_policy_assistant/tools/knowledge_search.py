from __future__ import annotations

from dataclasses import dataclass, field

from internal_policy_assistant.domain.models import Evidence, RetrievedChunk
from internal_policy_assistant.infrastructure.embeddings import EmbeddingProvider
from internal_policy_assistant.infrastructure.vectorstore import ChromaVectorStore


@dataclass(slots=True)
class KnowledgeSearchResult:
    chunks: list[RetrievedChunk]
    citations: list[str]
    evidence: list[Evidence] = field(default_factory=list)


class KnowledgeSearchTool:
    """Policy knowledge search — optionally backed by a HybridRetriever.

    When a ``hybrid_retriever`` is provided the tool uses PageIndex + vector
    fallback and returns structured ``Evidence``.  Otherwise it falls back to
    the original Chroma-only path so existing call-sites keep working.
    """

    def __init__(
        self,
        embedding_provider: EmbeddingProvider,
        vectorstore: ChromaVectorStore,
        top_k: int = 3,
        hybrid_retriever: object | None = None,
    ) -> None:
        self.embedding_provider = embedding_provider
        self.vectorstore = vectorstore
        self.top_k = top_k
        self._hybrid = hybrid_retriever  # HybridRetriever (optional)

    def run(self, query: str) -> KnowledgeSearchResult:
        # ── Hybrid path (PageIndex + vector fallback) ────────────────
        if self._hybrid is not None:
            evidence: list[Evidence] = self._hybrid.retrieve(  # type: ignore[attr-defined]
                query, top_k=self.top_k
            )
            chunks = [
                RetrievedChunk(
                    chunk_id=e.section_id,
                    text=e.text,
                    metadata={
                        "file_name": e.source_path.rsplit("/", 1)[-1] if e.source_path else "",
                        "source_path": e.source_path,
                        "policy_id": e.policy_id,
                        "version": e.version,
                        "effective_date": e.effective_date,
                        "section_id": e.section_id,
                        "heading": e.heading,
                        "owner": e.owner,
                        "status": e.status,
                    },
                    score=e.score,
                )
                for e in evidence
            ]
            citations = self._build_evidence_citations(evidence)
            return KnowledgeSearchResult(chunks=chunks, citations=citations, evidence=evidence)

        # ── Legacy Chroma-only path ──────────────────────────────────
        query_embedding = self.embedding_provider.embed_query(query)
        chunks = self.vectorstore.query(query_embedding=query_embedding, top_k=self.top_k)
        citations = self._build_citations(chunks)
        return KnowledgeSearchResult(chunks=chunks, citations=citations)

    def compare(self, policy_a: str, policy_b: str, topic: str = "") -> KnowledgeSearchResult:
        """Compare two policies — requires hybrid retriever."""
        if self._hybrid is None:
            return KnowledgeSearchResult(chunks=[], citations=[], evidence=[])
        evidence: list[Evidence] = self._hybrid.compare(  # type: ignore[attr-defined]
            policy_a, policy_b, topic
        )
        chunks = [
            RetrievedChunk(
                chunk_id=e.section_id,
                text=e.text,
                metadata={
                    "policy_id": e.policy_id,
                    "version": e.version,
                    "effective_date": e.effective_date,
                    "section_id": e.section_id,
                    "heading": e.heading,
                },
                score=e.score,
            )
            for e in evidence
        ]
        citations = self._build_evidence_citations(evidence)
        return KnowledgeSearchResult(chunks=chunks, citations=citations, evidence=evidence)

    @staticmethod
    def _build_citations(chunks: list[RetrievedChunk]) -> list[str]:
        citations: list[str] = []
        for chunk in chunks:
            file_name = chunk.metadata.get("file_name", "unknown")
            chunk_index = chunk.metadata.get("chunk_index", "?")
            citations.append(f"{file_name}#chunk-{chunk_index}")
        return citations

    @staticmethod
    def _build_evidence_citations(evidence: list[Evidence]) -> list[str]:
        citations: list[str] = []
        for e in evidence:
            parts = [e.policy_id or "unknown", e.section_id or "?"]
            if e.version:
                parts.append(f"v{e.version}")
            citations.append(" / ".join(parts))
        return citations
