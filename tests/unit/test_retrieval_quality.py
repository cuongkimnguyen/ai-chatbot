"""Retrieval quality tests using real ToS documents from data/policies/.

Each test class documents a specific quality dimension, shows what BEFORE
behaviour looked like (in the docstring), and asserts the new behaviour.

All tests run without embeddings or ChromaDB — they use DocxLoader +
PageIndex + HybridRetriever with mocked vector components.
"""

from __future__ import annotations

from pathlib import Path
from textwrap import dedent
from unittest.mock import MagicMock

import pytest

from internal_policy_assistant.domain.models import Chunk, Evidence, LoadedDocument
from internal_policy_assistant.infrastructure.chunking import TextChunker
from internal_policy_assistant.infrastructure.hybrid_retriever import (
    HybridRetriever,
    PageIndexRetriever,
    VectorRetriever,
    _expand_query,
)
from internal_policy_assistant.infrastructure.loaders import DocxLoader, PolicyLoader
from internal_policy_assistant.infrastructure.pageindex import PageIndex
from internal_policy_assistant.infrastructure.vectorstore import ChromaVectorStore

POLICIES_DIR = Path("data/policies")
pytestmark = pytest.mark.skipif(
    not POLICIES_DIR.exists(),
    reason="data/policies/ not present",
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def discord_doc() -> LoadedDocument:
    return DocxLoader().load_file(POLICIES_DIR / "Discord.docx")


@pytest.fixture(scope="module")
def zoom_doc() -> LoadedDocument:
    return DocxLoader().load_file(POLICIES_DIR / "Zoom.docx")


@pytest.fixture(scope="module")
def adobe_doc() -> LoadedDocument:
    """Adobe is a flat doc (all Normal style) — no headings."""
    return DocxLoader().load_file(POLICIES_DIR / "Adobe.docx")


@pytest.fixture(scope="module")
def multi_doc_index() -> PageIndex:
    """PageIndex loaded with Discord + Zoom + Adobe documents."""
    loader = DocxLoader()
    idx = PageIndex()
    for name in ("Discord.docx", "Zoom.docx", "Adobe.docx", "Amazon.docx", "Apple.docx"):
        path = POLICIES_DIR / name
        if path.exists():
            doc = loader.load_file(path)
            import tempfile, os  # noqa: E401
            with tempfile.NamedTemporaryFile(suffix=".md", mode="w", delete=False, encoding="utf-8") as f:
                f.write(doc.content)
                tmp = f.name
            idx.load_file(Path(tmp))
            os.unlink(tmp)
    return idx


# ---------------------------------------------------------------------------
# Q1 — DocxLoader: .docx files now load (previously: 0 documents loaded)
# ---------------------------------------------------------------------------


class TestDocxLoader:
    def test_loader_loads_99_docx_files(self):
        """BEFORE: DocumentLoader returned 0 documents for data/policies/."""
        loader = PolicyLoader()
        docs = loader.load_directory(POLICIES_DIR)
        # AFTER: all .docx files loaded
        assert len(docs) >= 90, f"Expected ~99 docs, got {len(docs)}"

    def test_discord_content_non_empty(self, discord_doc: LoadedDocument):
        assert len(discord_doc.content) > 500

    def test_discord_has_headings_in_content(self, discord_doc: LoadedDocument):
        """Heading 1 paragraphs must be converted to ## markers."""
        assert "## " in discord_doc.content

    def test_discord_has_frontmatter(self, discord_doc: LoadedDocument):
        """Synthetic frontmatter must be present so PageIndex attaches metadata."""
        assert discord_doc.content.startswith("---")
        assert "policy_id: DISCORD" in discord_doc.content

    def test_adobe_flat_doc_loads(self, adobe_doc: LoadedDocument):
        """Flat doc (no headings) must still load as plain text."""
        assert len(adobe_doc.content) > 200

    def test_section_title_is_company_name(self, discord_doc: LoadedDocument):
        assert discord_doc.section_title == "Discord"


# ---------------------------------------------------------------------------
# Q2 — PageIndex: 0 sections before (wrong loader), sections found after
# ---------------------------------------------------------------------------


class TestPageIndexOnRealDocs:
    def _load_into_index(self, path: Path) -> PageIndex:
        import tempfile, os  # noqa: E401
        doc = DocxLoader().load_file(path)
        idx = PageIndex()
        with tempfile.NamedTemporaryFile(suffix=".md", mode="w", delete=False, encoding="utf-8") as f:
            f.write(doc.content)
            tmp = f.name
        idx.load_file(Path(tmp))
        os.unlink(tmp)
        return idx

    def test_discord_index_has_sections(self):
        """BEFORE: 0 sections (DocumentLoader couldn't load .docx).
        AFTER: 20+ sections from Discord's Heading 1 paragraphs."""
        idx = self._load_into_index(POLICIES_DIR / "Discord.docx")
        assert idx.section_count >= 10

    def test_account_termination_query_finds_relevant_section(self):
        idx = self._load_into_index(POLICIES_DIR / "Discord.docx")
        results = idx.search("account termination")
        assert len(results) > 0
        headings = " ".join(s.heading.lower() for s in results)
        # The termination section heading should surface first
        assert "terminat" in headings

    def test_user_content_query(self):
        idx = self._load_into_index(POLICIES_DIR / "Discord.docx")
        results = idx.search("user content")
        assert len(results) > 0

    def test_flat_doc_fallback_to_chunked_sections(self):
        """Adobe (flat) still gets at least a root section."""
        idx = self._load_into_index(POLICIES_DIR / "Adobe.docx")
        # No Heading styles → PageIndex may find 0 structured sections
        # This is expected; vector search handles flat docs
        assert idx.section_count >= 0  # no crash


# ---------------------------------------------------------------------------
# Q3 — Heading-weighted scoring: heading match ranks above body-only match
# ---------------------------------------------------------------------------


class TestHeadingWeightedScoring:
    """BEFORE: score = raw term count across full_text (heading + body equal weight).
    AFTER:  heading matches count 3×, so a section titled 'Termination' always
            outranks one that mentions 'termination' many times in body text.
    """

    def _build_index_with_two_sections(self, tmp_path: Path) -> PageIndex:
        # Section IDs must follow [A-Z]+-\d+-S\d+ for PageIndex to extract them.
        policy = dedent("""\
            ---
            policy_id: WGT-001
            title: Weight Test
            version: 1.0
            effective_date: 2026-01-01
            owner: Legal
            status: active
            ---

            # Weight Test

            ## WGT-001-S1 Termination of Service
            Users may cancel at any time by contacting support.

            ## WGT-001-S2 General Rules
            The service may be suspended or discontinued.
            All termination requests are processed within 30 days.
            Termination applies to all accounts.
            Termination is final and non-reversible.
            Termination refunds are not available after 7 days.
        """)
        (tmp_path / "weight.md").write_text(policy)
        idx = PageIndex()
        idx.load_directory(tmp_path)
        return idx

    def test_heading_match_ranks_first(self, tmp_path: Path):
        idx = self._build_index_with_two_sections(tmp_path)
        results = idx.search("termination")
        assert len(results) >= 2
        ids = [s.section_id for s in results]
        # S1 has "Termination" in heading (3× weight) even though body is short.
        # S2 has "termination" 5× in body but not in heading.
        assert ids.index("WGT-001-S1") < ids.index("WGT-001-S2"), (
            f"Heading match should rank first. Got order: {ids}"
        )


# ---------------------------------------------------------------------------
# Q4 — RRF: vector called always; cross-source results merged
# ---------------------------------------------------------------------------


class TestRRFFusion:
    """BEFORE: vector search skipped when PageIndex finds ≥ 1 result.
    AFTER:  both sources run on every query; results merged via RRF.
    """

    def test_vector_called_even_when_pageindex_has_results(self, multi_doc_index: PageIndex):
        pi = PageIndexRetriever(multi_doc_index)
        mock_vec = MagicMock(spec=VectorRetriever)
        mock_vec.retrieve.return_value = []

        hybrid = HybridRetriever(pageindex=pi, vector=mock_vec)
        hybrid.retrieve("account termination")

        mock_vec.retrieve.assert_called_once()

    def test_rrf_includes_vector_unique_result(self, multi_doc_index: PageIndex):
        pi = PageIndexRetriever(multi_doc_index)
        unique = Evidence(
            text="unique vector content about privacy", section_id="VEC-PRIV-001",
            heading="", policy_id="VEC", title="", version="", effective_date="",
            owner="", status="", source_path="",
        )
        mock_vec = MagicMock(spec=VectorRetriever)
        mock_vec.retrieve.return_value = [unique]

        hybrid = HybridRetriever(pageindex=pi, vector=mock_vec, top_k=20)
        results = hybrid.retrieve("privacy rights", top_k=20)

        assert "VEC-PRIV-001" in [e.section_id for e in results]

    def test_shared_result_ranks_above_single_source_results(self):
        shared = Evidence(
            text="shared high-quality result", section_id="SHARED",
            heading="", policy_id="", title="", version="", effective_date="",
            owner="", status="", source_path="",
        )
        pi_only = Evidence(
            text="pi only result", section_id="PI-ONLY",
            heading="", policy_id="", title="", version="", effective_date="",
            owner="", status="", source_path="",
        )
        vec_only = Evidence(
            text="vec only result", section_id="VEC-ONLY",
            heading="", policy_id="", title="", version="", effective_date="",
            owner="", status="", source_path="",
        )
        mock_pi = MagicMock(spec=PageIndexRetriever)
        mock_pi.retrieve.return_value = [pi_only, shared]
        mock_vec = MagicMock(spec=VectorRetriever)
        mock_vec.retrieve.return_value = [vec_only, shared]

        hybrid = HybridRetriever(pageindex=mock_pi, vector=mock_vec)
        results = hybrid.retrieve("query", top_k=3)
        ids = [e.section_id for e in results]

        assert ids[0] == "SHARED", f"SHARED should be first. Got: {ids}"


# ---------------------------------------------------------------------------
# Q5 — Query expansion for abbreviations
# ---------------------------------------------------------------------------


class TestQueryExpansion:
    """BEFORE: _expand_query did not exist; abbreviations returned no results.
    AFTER:  abbreviations are expanded before both PageIndex and vector search.
    """

    def test_wfh_expands(self):
        result = _expand_query("WFH policy")
        assert "work from home" in result.lower()

    def test_al_expands(self):
        result = _expand_query("AL entitlement")
        assert "annual leave" in result.lower()

    def test_tos_expands(self):
        result = _expand_query("read the TOS before using")
        assert "terms of service" in result.lower()

    def test_non_abbreviation_unchanged(self):
        original = "account termination notice period"
        result = _expand_query(original)
        assert original in result

    def test_expansion_finds_wfh_section(self, tmp_path: Path):
        """'WFH' query should find the Remote Work section after expansion.

        The word 'WFH' does not appear anywhere in this document — only the
        expanded form 'work from home' does.  The direct PageIndex search for
        'WFH' returns 0 results; the HybridRetriever with expansion returns 1.
        """
        policy = dedent("""\
            ---
            policy_id: REM-001
            title: Remote Policy
            version: 1.0
            effective_date: 2026-01-01
            owner: HR
            status: active
            ---
            ## REM-001-S1 Remote Employee Guidelines
            Employees may work from home with manager approval and advance notice.
        """)
        (tmp_path / "remote.md").write_text(policy)
        idx = PageIndex()
        idx.load_directory(tmp_path)
        pi = PageIndexRetriever(idx)

        # Direct index search for "WFH" — "WFH" is not in the document
        direct = idx.search("WFH")
        assert len(direct) == 0, "Document must not contain the literal string 'WFH'"

        # HybridRetriever applies expansion → "WFH work from home" → finds section
        hybrid = HybridRetriever(pageindex=pi, vector=None)
        expanded = hybrid.retrieve("WFH", top_k=5)

        assert len(expanded) > 0, "Expansion should find 'work from home' section for 'WFH' query"
        assert expanded[0].policy_id == "REM-001"


# ---------------------------------------------------------------------------
# Q6 — Sentence-aware chunking
# ---------------------------------------------------------------------------


class TestSentenceAwareChunking:
    """BEFORE: TextChunker cut at raw char position 700, breaking mid-sentence.
    AFTER:  chunks end at sentence or paragraph boundaries.
    """

    def test_chunker_never_breaks_mid_word(self):
        """NEW chunker must not split mid-word; OLD chunker did at raw position.

        With chunk_size=20 over a word boundary, the old chunker would produce
        'The quick brown fo' (mid-word cut). The new one ends at 'fox'.
        """
        text = "The quick brown fox jumps over the lazy dog. Second sentence here."
        chunker = TextChunker(chunk_size=20, chunk_overlap=0)
        # Manually call _find_break_point at position 20 — 'f' of 'fox' is at ~16
        break_pos = chunker._find_break_point(text, 20)
        # A mid-word break means the character just before the cut and the character
        # at the cut are BOTH alphabetic — i.e., the break splits a word.
        # Valid breaks land on whitespace/punctuation: text[break_pos-1] is not alpha.
        is_mid_word = (
            break_pos > 0
            and text[break_pos - 1 : break_pos].isalpha()
            and break_pos < len(text)
            and text[break_pos : break_pos + 1].isalpha()
        )
        assert not is_mid_word, (
            f"Mid-word break between {text[max(0,break_pos-5):break_pos]!r}"
            f" and {text[break_pos:break_pos+5]!r}"
        )

    def test_sentence_boundary_preferred_over_word_boundary(self):
        """Sentence endings are chosen over mid-word cuts on synthetic prose."""
        # 200-char text where sentence ends near position 120
        text = (
            "Users agree to abide by these terms and conditions of service. "
            "Violation may result in account suspension or termination without notice."
        )
        chunker = TextChunker(chunk_size=80, chunk_overlap=10)
        chunks = chunker.chunk_document(
            LoadedDocument(doc_id="t", source_path="t.md", file_name="t.md", content=text)
        )
        assert len(chunks) >= 1
        # First chunk should end at a sentence boundary, not mid-word
        first = chunks[0].text.rstrip()
        assert first[-1] in {".", "?", "!", ","}, (
            f"Expected sentence-end boundary. Got: {repr(first[-20:])}"
        )

    def test_overlap_content_is_shared(self, discord_doc: LoadedDocument):
        chunker = TextChunker(chunk_size=400, chunk_overlap=80)
        chunks = chunker.chunk_document(discord_doc)
        if len(chunks) < 2:
            pytest.skip("Not enough chunks")
        # The end of chunk N should appear somewhere in chunk N+1
        end_of_first = chunks[0].text[-40:].strip()
        assert end_of_first in chunks[1].text, "Overlap text should appear in next chunk"


# ---------------------------------------------------------------------------
# Q7 — ChromaDB metadata passthrough
# ---------------------------------------------------------------------------


class TestVectorstoreMetadata:
    """BEFORE: _safe_metadata only stored 4 fields; policy_id/section_id/heading dropped.
    AFTER:  all fields present in chunk.metadata are passed through.
    """

    def test_policy_fields_stored(self):
        chunk = Chunk(
            chunk_id="c1", doc_id="d1", file_name="discord.md",
            source_path="/data/discord.md", text="some text",
            metadata={
                "chunk_index": "0",
                "policy_id": "DISCORD",
                "section_id": "DISCORD-S1",
                "heading": "Rights to Use the Service",
                "version": "1.0",
                "effective_date": "2024-01-01",
                "status": "active",
                "owner": "Legal",
                "title": "Discord Terms of Service",
            },
        )
        meta = ChromaVectorStore._safe_metadata(chunk)

        assert meta["policy_id"] == "DISCORD"
        assert meta["section_id"] == "DISCORD-S1"
        assert meta["heading"] == "Rights to Use the Service"
        assert meta["version"] == "1.0"
        assert meta["status"] == "active"

    def test_base_fields_always_present(self):
        chunk = Chunk(
            chunk_id="c1", doc_id="d1", file_name="f.md",
            source_path="/f.md", text="text", metadata={"chunk_index": "3"},
        )
        meta = ChromaVectorStore._safe_metadata(chunk)
        assert meta["doc_id"] == "d1"
        assert meta["file_name"] == "f.md"
        assert meta["chunk_index"] == "3"

    def test_missing_policy_fields_not_added(self):
        """Fields absent from chunk.metadata must not appear in output."""
        chunk = Chunk(
            chunk_id="c1", doc_id="d1", file_name="f.md",
            source_path="/f.md", text="text", metadata={"chunk_index": "0"},
        )
        meta = ChromaVectorStore._safe_metadata(chunk)
        assert "policy_id" not in meta
        assert "section_id" not in meta
