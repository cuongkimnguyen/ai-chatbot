"""Hybrid retriever: parallel PageIndex + vector search fused with Reciprocal Rank Fusion.

Both sources run on every query; results are merged via RRF so strong signals
from either backend boost the final rank.  This replaces the old sequential
fallback (PageIndex first, vector only if < min results) which caused vector
search to be skipped whenever PageIndex found even one low-quality match.

Query expansion maps common HR/ToS abbreviations to their full forms before
search, improving recall for short queries like "WFH" or "AL quota".

RRF formula: score(d) = Σ 1 / (k + rank + 1) for each result list, k=60.
Higher combined score = better final rank.
Deduplication is by section_id (structured) or text prefix (vector chunks).
"""

from __future__ import annotations

import logging
import re
from typing import Protocol, Sequence

from internal_policy_assistant.domain.models import Evidence, RetrievedChunk
from internal_policy_assistant.infrastructure.pageindex import PageIndex

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Query expansion — common abbreviations in HR / ToS documents
# ---------------------------------------------------------------------------

_EXPANSIONS: list[tuple[str, str]] = [
    (r"\bwfh\b", "work from home"),
    (r"\bal\b", "annual leave"),
    (r"\bsl\b", "sick leave"),
    (r"\bpl\b", "parental leave"),
    (r"\bml\b", "maternity leave"),
    (r"\bhr\b", "human resources"),
    (r"\btos\b", "terms of service"),
    (r"\btos\b", "terms and conditions"),
    (r"\bpii\b", "personal identifiable information"),
    (r"\bgdpr\b", "general data protection regulation"),
    (r"\bpip\b", "performance improvement plan"),
    (r"\bpto\b", "paid time off"),
    (r"\bip\b", "intellectual property"),
    (r"\bsla\b", "service level agreement"),
]


def _expand_query(query: str) -> str:
    """Append expanded full-form terms for known abbreviations.

    The original query is preserved verbatim; expansions are appended so
    exact matches still score correctly alongside semantic matches.
    """
    additions: list[str] = []
    for pattern, expansion in _EXPANSIONS:
        if re.search(pattern, query, re.IGNORECASE):
            additions.append(expansion)
    if additions:
        return query + " " + " ".join(additions)
    return query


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
        """Convert RetrievedChunks to Evidence using all stored metadata fields."""
        evidence: list[Evidence] = []
        for c in chunks:
            meta = c.metadata or {}
            evidence.append(
                Evidence(
                    text=c.text,
                    section_id=meta.get("section_id", meta.get("chunk_index", c.chunk_id)),
                    heading=meta.get("heading", ""),
                    policy_id=meta.get("policy_id", ""),
                    title=meta.get("title", ""),
                    version=meta.get("version", ""),
                    effective_date=meta.get("effective_date", ""),
                    owner=meta.get("owner", ""),
                    status=meta.get("status", ""),
                    source_path=meta.get("source_path", meta.get("file_name", "")),
                    score=c.score,
                )
            )
        return evidence


# ---------------------------------------------------------------------------
# Hybrid retriever — parallel RRF fusion
# ---------------------------------------------------------------------------

_RRF_K = 60  # standard constant; moderates influence of top-ranked items


class HybridRetriever:
    """Run PageIndex AND vector search in parallel; merge results via RRF.

    Old sequential behaviour (PageIndex → early-return if ≥ min_results →
    vector fallback) is replaced: both sources always run, then a single
    ranked list is produced by Reciprocal Rank Fusion.

    ``min_pageindex_results`` is retained as a keyword argument for backward
    compatibility but is no longer used.
    """

    def __init__(
        self,
        pageindex: PageIndexRetriever | None = None,
        vector: VectorRetriever | None = None,
        min_pageindex_results: int = 1,  # noqa: ARG002  kept for backward compat; ignored
        top_k: int = 5,
    ) -> None:
        self._pageindex = pageindex
        self._vector = vector
        self._top_k = top_k

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def retrieve(self, query: str, *, top_k: int | None = None) -> list[Evidence]:
        k = top_k if top_k is not None else self._top_k
        expanded = _expand_query(query)

        pi_results: list[Evidence] = []
        vec_results: list[Evidence] = []

        # Run both sources — always, regardless of individual result counts
        if self._pageindex is not None:
            pi_results = self._pageindex.retrieve(expanded, top_k=k * 2)
            logger.debug("PageIndex returned %d results for %r", len(pi_results), query)

        if self._vector is not None:
            vec_results = self._vector.retrieve(expanded, top_k=k * 2)
            logger.debug("Vector returned %d results for %r", len(vec_results), query)

        # Degenerate cases: only one source has results
        if not pi_results and not vec_results:
            return []
        if not pi_results:
            return vec_results[:k]
        if not vec_results:
            return pi_results[:k]

        return _rrf_merge(pi_results, vec_results, top_k=k)

    def compare(self, policy_a: str, policy_b: str, topic: str = "") -> list[Evidence]:
        if self._pageindex is not None:
            return self._pageindex.compare(policy_a, policy_b, topic)
        if self._vector is not None:
            return self._vector.compare(policy_a, policy_b, topic)
        return []


# ---------------------------------------------------------------------------
# RRF implementation
# ---------------------------------------------------------------------------


def _evidence_key(e: Evidence) -> str:
    """Stable deduplication key.

    Uses section_id when it is a real structured ID (not the fallback
    ``S-L{level}-{idx}`` auto-generated for unstructured text).
    Falls back to the first 100 characters of text.
    """
    if e.section_id and not e.section_id.startswith("S-L"):
        return e.section_id
    return e.text[:100]


def _rrf_merge(
    list_a: list[Evidence],
    list_b: list[Evidence],
    top_k: int = 5,
) -> list[Evidence]:
    """Merge two ranked Evidence lists using Reciprocal Rank Fusion.

    Each item scores 1 / (k + rank + 1) per list it appears in.
    Items appearing in both lists accumulate scores from both,
    so cross-source agreement naturally boosts their rank.
    """
    scores: dict[str, float] = {}
    by_key: dict[str, Evidence] = {}

    for rank, e in enumerate(list_a):
        key = _evidence_key(e)
        scores[key] = scores.get(key, 0.0) + 1.0 / (_RRF_K + rank + 1)
        by_key.setdefault(key, e)

    for rank, e in enumerate(list_b):
        key = _evidence_key(e)
        scores[key] = scores.get(key, 0.0) + 1.0 / (_RRF_K + rank + 1)
        by_key.setdefault(key, e)

    ranked = sorted(scores.items(), key=lambda x: x[1], reverse=True)
    return [by_key[k] for k, _ in ranked[:top_k]]
