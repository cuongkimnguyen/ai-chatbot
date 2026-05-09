"""Tests for KnowledgeSearchTool with hybrid retriever — evidence metadata,
comparison, fallback, and legacy Chroma path.

All tests run in DEMO_MODE (no real embeddings or Chroma needed).
"""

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
from internal_policy_assistant.tools.knowledge_search import KnowledgeSearchTool

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

LEAVE_POLICY = dedent("""\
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
    Full-time employees are eligible for annual leave.

    ## Article 2. Entitlement
    ### LEAVE-001-S2 Annual Leave Balance
    Employees receive 15 days per year based on tenure.
""")

WFH_POLICY = dedent("""\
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
    Employees may request WFH if role and manager approval allow.
""")


class FakeEmbedder:
    def embed_query(self, text: str) -> list[float]:
        return [0.0]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [[0.0]] * len(texts)


class FakeVectorStore:
    def __init__(self, chunks: list[RetrievedChunk] | None = None):
        self._chunks = chunks or []

    def query(self, query_embedding: list[float], top_k: int = 3) -> list[RetrievedChunk]:
        return self._chunks[:top_k]


@pytest.fixture()
def page_index(tmp_path: Path) -> PageIndex:
    (tmp_path / "leave.md").write_text(LEAVE_POLICY)
    (tmp_path / "wfh.md").write_text(WFH_POLICY)
    idx = PageIndex()
    idx.load_directory(tmp_path)
    return idx


@pytest.fixture()
def hybrid_retriever(page_index: PageIndex) -> HybridRetriever:
    return HybridRetriever(
        pageindex=PageIndexRetriever(page_index),
        vector=None,
    )


@pytest.fixture()
def search_tool(hybrid_retriever: HybridRetriever) -> KnowledgeSearchTool:
    return KnowledgeSearchTool(
        embedding_provider=FakeEmbedder(),
        vectorstore=FakeVectorStore(),
        top_k=5,
        hybrid_retriever=hybrid_retriever,
    )


# ---------------------------------------------------------------------------
# TC01: Policy Q&A with evidence metadata
# ---------------------------------------------------------------------------


class TestEvidenceMetadata:
    def test_result_contains_evidence_list(self, search_tool: KnowledgeSearchTool):
        result = search_tool.run("annual leave eligible")
        assert len(result.evidence) > 0
        assert all(isinstance(e, Evidence) for e in result.evidence)

    def test_evidence_has_policy_id(self, search_tool: KnowledgeSearchTool):
        result = search_tool.run("annual leave eligible")
        for e in result.evidence:
            assert e.policy_id in ("LEAVE-001", "WFH-001")

    def test_evidence_has_version(self, search_tool: KnowledgeSearchTool):
        result = search_tool.run("annual leave")
        for e in result.evidence:
            assert e.version == "2026.1"

    def test_evidence_has_effective_date(self, search_tool: KnowledgeSearchTool):
        result = search_tool.run("annual leave")
        for e in result.evidence:
            assert e.effective_date == "2026-01-01"

    def test_evidence_has_section_id(self, search_tool: KnowledgeSearchTool):
        result = search_tool.run("eligible employees")
        section_ids = [e.section_id for e in result.evidence]
        assert any(sid.startswith("LEAVE-001-S") or sid.startswith("WFH-001-S") for sid in section_ids)

    def test_evidence_has_heading(self, search_tool: KnowledgeSearchTool):
        result = search_tool.run("annual leave balance")
        headings = [e.heading for e in result.evidence]
        assert any("Balance" in h for h in headings)

    def test_evidence_has_owner(self, search_tool: KnowledgeSearchTool):
        result = search_tool.run("annual leave")
        for e in result.evidence:
            assert e.owner == "HR"

    def test_chunks_carry_structured_metadata(self, search_tool: KnowledgeSearchTool):
        """Chunks returned alongside evidence should mirror metadata keys."""
        result = search_tool.run("eligible employees")
        for chunk in result.chunks:
            assert "policy_id" in chunk.metadata
            assert "version" in chunk.metadata
            assert "effective_date" in chunk.metadata
            assert "section_id" in chunk.metadata

    def test_citations_include_policy_and_section(self, search_tool: KnowledgeSearchTool):
        result = search_tool.run("annual leave")
        for citation in result.citations:
            assert "LEAVE-001" in citation or "WFH-001" in citation


# ---------------------------------------------------------------------------
# TC02: Policy comparison
# ---------------------------------------------------------------------------


class TestPolicyComparison:
    def test_compare_returns_both_policies(self, search_tool: KnowledgeSearchTool):
        result = search_tool.compare("LEAVE-001", "WFH-001", "eligible")
        policy_ids = {e.policy_id for e in result.evidence}
        assert "LEAVE-001" in policy_ids
        assert "WFH-001" in policy_ids

    def test_compare_returns_evidence(self, search_tool: KnowledgeSearchTool):
        result = search_tool.compare("LEAVE-001", "WFH-001")
        assert len(result.evidence) > 0
        assert len(result.chunks) > 0

    def test_compare_citations_reference_both(self, search_tool: KnowledgeSearchTool):
        result = search_tool.compare("LEAVE-001", "WFH-001")
        citation_text = " ".join(result.citations)
        assert "LEAVE-001" in citation_text
        assert "WFH-001" in citation_text

    def test_compare_no_hybrid_returns_empty(self):
        tool = KnowledgeSearchTool(
            embedding_provider=FakeEmbedder(),
            vectorstore=FakeVectorStore(),
            hybrid_retriever=None,
        )
        result = tool.compare("LEAVE-001", "WFH-001")
        assert result.chunks == []
        assert result.evidence == []

    def test_compare_topic_filter(self, search_tool: KnowledgeSearchTool):
        result = search_tool.compare("LEAVE-001", "WFH-001", "eligible")
        for e in result.evidence:
            assert "eligible" in e.text.lower()


# ---------------------------------------------------------------------------
# Effective-date filtering (via PageIndex search)
# ---------------------------------------------------------------------------


class TestEffectiveDateFiltering:
    def test_active_policies_returned_by_default(self, search_tool: KnowledgeSearchTool):
        result = search_tool.run("eligible employees")
        for e in result.evidence:
            assert e.status == "active"

    def test_pageindex_date_filter(self, page_index: PageIndex):
        """PageIndex respects effective_before — sections from future policies excluded."""
        from datetime import date

        results = page_index.search("eligible", effective_before=date(2025, 1, 1))
        # All 2026 policies should be excluded
        assert len(results) == 0


# ---------------------------------------------------------------------------
# No-results / weak evidence
# ---------------------------------------------------------------------------


class TestNoResults:
    def test_no_results_for_unrelated_query(self, search_tool: KnowledgeSearchTool):
        result = search_tool.run("quantum physics dark matter")
        assert len(result.chunks) == 0
        assert len(result.evidence) == 0

    def test_no_results_citations_empty(self, search_tool: KnowledgeSearchTool):
        result = search_tool.run("xyzzy gibberish")
        assert result.citations == []


# ---------------------------------------------------------------------------
# Legacy Chroma-only path
# ---------------------------------------------------------------------------


class TestLegacyChromaPath:
    def test_no_hybrid_uses_vector_store(self):
        chunks = [
            RetrievedChunk(
                chunk_id="c1",
                text="Legacy chunk about leave policy",
                metadata={"file_name": "leave.md", "chunk_index": "0"},
                score=0.3,
            )
        ]
        tool = KnowledgeSearchTool(
            embedding_provider=FakeEmbedder(),
            vectorstore=FakeVectorStore(chunks),
            top_k=3,
            hybrid_retriever=None,
        )
        result = tool.run("leave policy")
        assert len(result.chunks) == 1
        assert result.chunks[0].chunk_id == "c1"
        # Legacy path has no Evidence objects
        assert result.evidence == []

    def test_legacy_citations_use_file_name(self):
        chunks = [
            RetrievedChunk(
                chunk_id="c1",
                text="text",
                metadata={"file_name": "leave.md", "chunk_index": "2"},
                score=0.5,
            )
        ]
        tool = KnowledgeSearchTool(
            embedding_provider=FakeEmbedder(),
            vectorstore=FakeVectorStore(chunks),
            hybrid_retriever=None,
        )
        result = tool.run("leave")
        assert result.citations == ["leave.md#chunk-2"]


# ---------------------------------------------------------------------------
# Vector fallback in hybrid mode
# ---------------------------------------------------------------------------


class TestHybridVectorFallback:
    def test_vector_used_when_pageindex_empty(self, page_index: PageIndex):
        """When PageIndex returns 0 results, vector results appear."""
        vec_chunks = [
            RetrievedChunk(
                chunk_id="v1",
                text="Vector result about obscure topic",
                metadata={"file_name": "misc.md", "chunk_index": "0"},
                score=0.4,
            )
        ]
        hybrid = HybridRetriever(
            pageindex=PageIndexRetriever(page_index),
            vector=VectorRetriever(FakeEmbedder(), FakeVectorStore(vec_chunks)),
        )
        tool = KnowledgeSearchTool(
            embedding_provider=FakeEmbedder(),
            vectorstore=FakeVectorStore(),
            hybrid_retriever=hybrid,
        )
        result = tool.run("obscure topic not in any policy")
        assert len(result.evidence) > 0
        # Should contain the vector result
        texts = [e.text for e in result.evidence]
        assert any("Vector result" in t for t in texts)

    def test_pageindex_preferred_over_vector(self, page_index: PageIndex):
        """When PageIndex has results, they appear first."""
        vec_chunks = [
            RetrievedChunk(
                chunk_id="v1",
                text="Vector fallback text",
                metadata={"file_name": "x.md", "chunk_index": "0"},
                score=0.9,
            )
        ]
        hybrid = HybridRetriever(
            pageindex=PageIndexRetriever(page_index),
            vector=VectorRetriever(FakeEmbedder(), FakeVectorStore(vec_chunks)),
            min_pageindex_results=1,
        )
        tool = KnowledgeSearchTool(
            embedding_provider=FakeEmbedder(),
            vectorstore=FakeVectorStore(),
            hybrid_retriever=hybrid,
        )
        result = tool.run("eligible employees")
        # First result should be from PageIndex (has policy_id)
        assert result.evidence[0].policy_id in ("LEAVE-001", "WFH-001")
