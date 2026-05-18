"""Tests for infrastructure/hybrid_retriever.py — HybridRetriever and VectorRetriever."""

from __future__ import annotations

from pathlib import Path
from textwrap import dedent

import pytest

from internal_policy_assistant.domain.models import Evidence, RetrievedChunk
from internal_policy_assistant.infrastructure.hybrid_retriever import (
    HybridRetriever,
    PageIndexRetriever,
    VectorRetriever,
)
from internal_policy_assistant.infrastructure.pageindex import PageIndex

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

POLICY_A = dedent("""\
    ---
    policy_id: LEAVE-001
    title: Annual Leave Policy
    version: 2026.1
    effective_date: 2026-01-01
    owner: HR
    status: active
    ---

    # Annual Leave Policy

    ## Article 1. Scope
    ### LEAVE-001-S1 Eligible Employees
    Full-time employees get annual leave.

    ## Article 2. Request
    ### LEAVE-001-S2 Leave Request
    Submit with start date, end date, and reason.
""")

POLICY_B = dedent("""\
    ---
    policy_id: WFH-001
    title: Work From Home Policy
    version: 2026.1
    effective_date: 2026-01-01
    owner: HR
    status: active
    ---

    # Work From Home Policy

    ## Article 1. Scope
    ### WFH-001-S1 Eligible Employees
    Remote work requires manager approval.
""")


class FakeEmbedder:
    """Returns dummy embeddings for testing."""

    def embed_query(self, text: str) -> list[float]:
        return [0.1, 0.2, 0.3]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [[0.1, 0.2, 0.3]] * len(texts)


class FakeVectorStore:
    """Returns canned RetrievedChunks."""

    def __init__(self, chunks: list[RetrievedChunk] | None = None):
        self._chunks = chunks or []

    def query(self, query_embedding: list[float], top_k: int = 3) -> list[RetrievedChunk]:
        return self._chunks[:top_k]


@pytest.fixture()
def page_index(tmp_path: Path) -> PageIndex:
    (tmp_path / "leave.md").write_text(POLICY_A)
    (tmp_path / "wfh.md").write_text(POLICY_B)
    idx = PageIndex()
    idx.load_directory(tmp_path)
    return idx


@pytest.fixture()
def pageindex_retriever(page_index: PageIndex) -> PageIndexRetriever:
    return PageIndexRetriever(page_index)


@pytest.fixture()
def vector_chunks() -> list[RetrievedChunk]:
    return [
        RetrievedChunk(
            chunk_id="vec-1",
            text="Vector chunk about leave entitlement",
            metadata={"file_name": "leave.md", "chunk_index": "0"},
            score=0.5,
        ),
        RetrievedChunk(
            chunk_id="vec-2",
            text="Vector chunk about WFH rules",
            metadata={"file_name": "wfh.md", "chunk_index": "0"},
            score=0.7,
        ),
    ]


@pytest.fixture()
def vector_retriever(vector_chunks: list[RetrievedChunk]) -> VectorRetriever:
    return VectorRetriever(
        embedding_provider=FakeEmbedder(),
        vectorstore=FakeVectorStore(vector_chunks),
        top_k=3,
    )


# ---------------------------------------------------------------------------
# PageIndexRetriever
# ---------------------------------------------------------------------------


class TestPageIndexRetriever:
    def test_retrieve_returns_evidence(self, pageindex_retriever: PageIndexRetriever):
        results = pageindex_retriever.retrieve("eligible employees")
        assert len(results) > 0
        assert all(isinstance(e, Evidence) for e in results)

    def test_evidence_has_metadata(self, pageindex_retriever: PageIndexRetriever):
        results = pageindex_retriever.retrieve("leave request")
        for e in results:
            assert e.policy_id
            assert e.version
            assert e.effective_date

    def test_compare_returns_both_policies(self, pageindex_retriever: PageIndexRetriever):
        results = pageindex_retriever.compare("LEAVE-001", "WFH-001", "eligible")
        policy_ids = {e.policy_id for e in results}
        assert "LEAVE-001" in policy_ids
        assert "WFH-001" in policy_ids


# ---------------------------------------------------------------------------
# VectorRetriever
# ---------------------------------------------------------------------------


class TestVectorRetriever:
    def test_retrieve_returns_evidence(self, vector_retriever: VectorRetriever):
        results = vector_retriever.retrieve("leave")
        assert len(results) > 0
        assert all(isinstance(e, Evidence) for e in results)

    def test_evidence_has_score(self, vector_retriever: VectorRetriever):
        results = vector_retriever.retrieve("leave")
        assert results[0].score == 0.5

    def test_compare_falls_back_to_search(self, vector_retriever: VectorRetriever):
        results = vector_retriever.compare("LEAVE-001", "WFH-001")
        assert len(results) > 0


# ---------------------------------------------------------------------------
# HybridRetriever
# ---------------------------------------------------------------------------


class TestHybridRetriever:
    def test_both_sources_run_when_pageindex_has_results(
        self, pageindex_retriever: PageIndexRetriever, vector_retriever: VectorRetriever
    ):
        """RRF: vector search must run even when PageIndex returns results."""
        from unittest.mock import MagicMock
        mock_vec = MagicMock(spec=VectorRetriever)
        mock_vec.retrieve.return_value = []

        hybrid = HybridRetriever(pageindex=pageindex_retriever, vector=mock_vec)
        results = hybrid.retrieve("eligible employees")

        assert len(results) > 0
        mock_vec.retrieve.assert_called_once()  # vector was called regardless

    def test_vector_only_when_pageindex_empty(
        self, pageindex_retriever: PageIndexRetriever, vector_retriever: VectorRetriever
    ):
        hybrid = HybridRetriever(pageindex=pageindex_retriever, vector=vector_retriever)
        # Query that won't match PageIndex keyword search
        results = hybrid.retrieve("xyzzy gibberish nonsense")
        # Vector (fake embedder) still returns its canned chunks
        assert len(results) > 0

    def test_pageindex_only_mode(self, pageindex_retriever: PageIndexRetriever):
        hybrid = HybridRetriever(pageindex=pageindex_retriever, vector=None)
        results = hybrid.retrieve("eligible")
        assert len(results) > 0

    def test_vector_only_mode(self, vector_retriever: VectorRetriever):
        hybrid = HybridRetriever(pageindex=None, vector=vector_retriever)
        results = hybrid.retrieve("leave")
        assert len(results) > 0

    def test_no_retrievers_returns_empty(self):
        hybrid = HybridRetriever(pageindex=None, vector=None)
        assert hybrid.retrieve("anything") == []

    def test_rrf_result_includes_evidence_from_both_sources(
        self, pageindex_retriever: PageIndexRetriever
    ):
        """RRF merge: final result must contain items from both sources."""
        from unittest.mock import MagicMock
        unique_vec = Evidence(
            text="unique vector content", section_id="VEC-UNIQUE-001",
            heading="", policy_id="VEC", title="", version="", effective_date="",
            owner="", status="", source_path="",
        )
        mock_vec = MagicMock(spec=VectorRetriever)
        mock_vec.retrieve.return_value = [unique_vec]

        hybrid = HybridRetriever(pageindex=pageindex_retriever, vector=mock_vec, top_k=10)
        results = hybrid.retrieve("eligible employees", top_k=10)

        section_ids = [e.section_id for e in results]
        assert "VEC-UNIQUE-001" in section_ids  # vector result present

    def test_rrf_cross_source_agreement_boosts_rank(self):
        """Item in both lists must rank above items in only one list."""
        from unittest.mock import MagicMock

        shared = Evidence(
            text="shared content", section_id="SHARED-001",
            heading="", policy_id="", title="", version="", effective_date="",
            owner="", status="", source_path="",
        )
        only_pi = Evidence(
            text="pi only", section_id="PI-ONLY-001",
            heading="", policy_id="", title="", version="", effective_date="",
            owner="", status="", source_path="",
        )
        only_vec = Evidence(
            text="vec only", section_id="VEC-ONLY-001",
            heading="", policy_id="", title="", version="", effective_date="",
            owner="", status="", source_path="",
        )

        mock_pi = MagicMock(spec=PageIndexRetriever)
        mock_pi.retrieve.return_value = [only_pi, shared]
        mock_vec = MagicMock(spec=VectorRetriever)
        mock_vec.retrieve.return_value = [only_vec, shared]

        hybrid = HybridRetriever(pageindex=mock_pi, vector=mock_vec)
        results = hybrid.retrieve("query", top_k=3)
        ids = [e.section_id for e in results]
        assert ids.index("SHARED-001") < ids.index("PI-ONLY-001")
        assert ids.index("SHARED-001") < ids.index("VEC-ONLY-001")

    def test_compare_delegates_to_pageindex(
        self, pageindex_retriever: PageIndexRetriever, vector_retriever: VectorRetriever
    ):
        hybrid = HybridRetriever(pageindex=pageindex_retriever, vector=vector_retriever)
        results = hybrid.compare("LEAVE-001", "WFH-001", "eligible")
        policy_ids = {e.policy_id for e in results}
        assert "LEAVE-001" in policy_ids
        assert "WFH-001" in policy_ids

    def test_compare_vector_fallback(self, vector_retriever: VectorRetriever):
        hybrid = HybridRetriever(pageindex=None, vector=vector_retriever)
        results = hybrid.compare("LEAVE-001", "WFH-001")
        assert len(results) > 0

    def test_top_k_respected(
        self, pageindex_retriever: PageIndexRetriever, vector_retriever: VectorRetriever
    ):
        hybrid = HybridRetriever(pageindex=pageindex_retriever, vector=vector_retriever)
        results = hybrid.retrieve("employees", top_k=2)
        assert len(results) <= 2

    def test_deduplication(
        self, pageindex_retriever: PageIndexRetriever, vector_retriever: VectorRetriever
    ):
        hybrid = HybridRetriever(pageindex=pageindex_retriever, vector=vector_retriever)
        results = hybrid.retrieve("employees", top_k=20)
        texts = [e.text[:100] for e in results]
        assert len(texts) == len(set(texts)), "Duplicate evidence found"

    def test_min_pageindex_results_ignored_for_backward_compat(
        self, pageindex_retriever: PageIndexRetriever, vector_retriever: VectorRetriever
    ):
        """min_pageindex_results kwarg accepted but does not change behaviour."""
        from unittest.mock import MagicMock
        mock_vec = MagicMock(spec=VectorRetriever)
        mock_vec.retrieve.return_value = []

        hybrid = HybridRetriever(
            pageindex=pageindex_retriever, vector=mock_vec, min_pageindex_results=999
        )
        hybrid.retrieve("eligible")
        mock_vec.retrieve.assert_called_once()  # still called
