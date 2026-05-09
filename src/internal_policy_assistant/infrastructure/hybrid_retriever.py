"""Hybrid retriever: PageIndex tree-search first, Chroma vector fallback.

Implements the ``PolicyRetriever`` protocol so consumers (e.g. knowledge_search
tool, agent) are decoupled from the retrieval strategy.
"""

from __future__ import annotations

import logging
from typing import Protocol, Sequence

from internal_policy_assistant.domain.models import Evidence, RetrievedChunk
from internal_policy_assistant.infrastructure.pageindex import PageIndex

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Protocol — any retriever must satisfy this
# ---------------------------------------------------------------------------


class PolicyRetriever(Protocol):
    """Minimal interface for policy retrieval."""

    def retrieve(self, query: str, *, top_k: int = 5) -> list[Evidence]: ...

    def compare(self, policy_a: str, policy_b: str, topic: str = "") -> list[Evidence]: ...


# ---------------------------------------------------------------------------
# PageIndex-only retriever
# ---------------------------------------------------------------------------


class PageIndexRetriever:
    """Retriever backed solely by the in-memory PageIndex."""

    def __init__(self, index: PageIndex) -> None:
        self._index = index

    def retrieve(self, query: str, *, top_k: int = 5) -> list[Evidence]:
        sections = self._index.search(query, top_k=top_k)
        return self._index.sections_to_evidence(sections)

    def compare(self, policy_a: str, policy_b: str, topic: str = "") -> list[Evidence]:
        sections = self._index.compare_policies(policy_a, policy_b, topic)
        return self._index.sections_to_evidence(sections)


# ---------------------------------------------------------------------------
# Vector-only retriever (wraps existing Chroma infra)
# ---------------------------------------------------------------------------


class VectorRetriever:
    """Retriever backed by Chroma vector search (existing infrastructure)."""

    def __init__(
        self,
        embedding_provider: object,  # EmbeddingProvider protocol
        vectorstore: object,  # ChromaVectorStore
        top_k: int = 3,
    ) -> None:
        self._embedder = embedding_provider
        self._store = vectorstore
        self._top_k = top_k

    def retrieve(self, query: str, *, top_k: int | None = None) -> list[Evidence]:
        k = top_k or self._top_k
        query_embedding = self._embedder.embed_query(query)  # type: ignore[attr-defined]
        chunks: list[RetrievedChunk] = self._store.query(  # type: ignore[attr-defined]
            query_embedding=query_embedding, top_k=k
        )
        return self._chunks_to_evidence(chunks)

    def compare(self, policy_a: str, policy_b: str, topic: str = "") -> list[Evidence]:
        # Vector search doesn't natively support policy comparison —
        # search for both policy names + topic as a combined query.
        query = f"{policy_a} {policy_b} {topic}".strip()
        return self.retrieve(query, top_k=self._top_k * 2)

    @staticmethod
    def _chunks_to_evidence(chunks: Sequence[RetrievedChunk]) -> list[Evidence]:
        """Best-effort conversion from RetrievedChunk (no structured metadata)."""
        evidence: list[Evidence] = []
        for c in chunks:
            meta = c.metadata or {}
            evidence.append(
                Evidence(
                    text=c.text,
                    section_id=meta.get("chunk_index", c.chunk_id),
                    heading="",
                    policy_id="",
                    title="",
                    version="",
                    effective_date="",
                    owner="",
                    status="",
                    source_path=meta.get("source_path", meta.get("file_name", "")),
                    score=c.score,
                )
            )
        return evidence


# ---------------------------------------------------------------------------
# Hybrid retriever
# ---------------------------------------------------------------------------


class HybridRetriever:
    """Try PageIndex first; fall back to vector search if too few results.

    Parameters
    ----------
    pageindex : PageIndexRetriever | None
        If ``None``, vector-only mode is used.
    vector : VectorRetriever | None
        If ``None``, PageIndex-only mode is used.
    min_pageindex_results : int
        Minimum sections PageIndex must return before the vector fallback
        is skipped.
    """

    def __init__(
        self,
        pageindex: PageIndexRetriever | None = None,
        vector: VectorRetriever | None = None,
        min_pageindex_results: int = 1,
    ) -> None:
        self._pageindex = pageindex
        self._vector = vector
        self._min_results = min_pageindex_results

    def retrieve(self, query: str, *, top_k: int = 5) -> list[Evidence]:
        results: list[Evidence] = []

        # 1. Try PageIndex
        if self._pageindex is not None:
            results = self._pageindex.retrieve(query, top_k=top_k)
            if len(results) >= self._min_results:
                logger.debug("PageIndex returned %d results — skipping vector", len(results))
                return results
            logger.debug("PageIndex returned %d results — trying vector fallback", len(results))

        # 2. Vector fallback
        if self._vector is not None:
            vector_results = self._vector.retrieve(query, top_k=top_k)
            # Merge: PageIndex results first (structured), then vector (unstructured)
            seen_texts = {e.text[:100] for e in results}
            for ve in vector_results:
                if ve.text[:100] not in seen_texts:
                    results.append(ve)
                    seen_texts.add(ve.text[:100])
            return results[:top_k]

        return results

    def compare(self, policy_a: str, policy_b: str, topic: str = "") -> list[Evidence]:
        if self._pageindex is not None:
            return self._pageindex.compare(policy_a, policy_b, topic)
        if self._vector is not None:
            return self._vector.compare(policy_a, policy_b, topic)
        return []
