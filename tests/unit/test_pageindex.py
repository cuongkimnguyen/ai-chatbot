"""Tests for infrastructure/pageindex.py — section-aware markdown parser and index."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from textwrap import dedent

import pytest

from internal_policy_assistant.infrastructure.pageindex import (
    PageIndex,
    _parse_frontmatter,
    parse_policy_sections,
)

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

SAMPLE_POLICY = dedent("""\
    ---
    policy_id: TEST-001
    title: Test Policy
    version: 2026.1
    effective_date: 2026-01-01
    owner: HR
    status: active
    ---

    # Test Policy

    ## Article 1. Scope
    ### TEST-001-S1 Eligible Employees
    Full-time employees are eligible.

    #### Exceptions
    Contractors are excluded.

    ## Article 2. Process
    ### TEST-001-S2 Request Process
    Submit a request with start date and reason.
""")

SAMPLE_INACTIVE = dedent("""\
    ---
    policy_id: OLD-001
    title: Old Policy
    version: 2024.1
    effective_date: 2024-06-01
    owner: HR
    status: archived
    ---

    # Old Policy

    ## Article 1. Legacy
    ### OLD-001-S1 Legacy Rule
    This rule is no longer active.
""")


# ---------------------------------------------------------------------------
# Frontmatter parsing
# ---------------------------------------------------------------------------


class TestParseFrontmatter:
    def test_extracts_metadata(self):
        meta, body = _parse_frontmatter(SAMPLE_POLICY)
        assert meta["policy_id"] == "TEST-001"
        assert meta["title"] == "Test Policy"
        assert meta["version"] == "2026.1"
        assert meta["effective_date"] == "2026-01-01"
        assert meta["owner"] == "HR"
        assert meta["status"] == "active"

    def test_body_does_not_contain_frontmatter(self):
        _, body = _parse_frontmatter(SAMPLE_POLICY)
        assert "---" not in body.split("\n", 1)[0]
        assert "# Test Policy" in body

    def test_no_frontmatter(self):
        meta, body = _parse_frontmatter("# Just a heading\nSome text.")
        assert meta == {}
        assert "# Just a heading" in body


# ---------------------------------------------------------------------------
# Section parsing
# ---------------------------------------------------------------------------


class TestParsePolicySections:
    def test_section_count(self):
        sections = parse_policy_sections(SAMPLE_POLICY, source_path="test.md")
        # Expect: # Test Policy, ## Article 1, ### TEST-001-S1, #### Exceptions,
        #         ## Article 2, ### TEST-001-S2
        assert len(sections) == 6

    def test_section_ids_extracted(self):
        sections = parse_policy_sections(SAMPLE_POLICY)
        ids = [s.section_id for s in sections]
        assert "TEST-001-S1" in ids
        assert "TEST-001-S2" in ids

    def test_heading_levels(self):
        sections = parse_policy_sections(SAMPLE_POLICY)
        by_id = {s.section_id: s for s in sections}
        assert by_id["TEST-001-S1"].level == 3
        assert by_id["TEST-001-S2"].level == 3

    def test_parent_heading(self):
        sections = parse_policy_sections(SAMPLE_POLICY)
        by_id = {s.section_id: s for s in sections}
        s1 = by_id["TEST-001-S1"]
        assert s1.parent_heading is not None
        assert "Article 1" in s1.parent_heading

    def test_policy_metadata_attached(self):
        sections = parse_policy_sections(SAMPLE_POLICY)
        for s in sections:
            assert s.policy is not None
            assert s.policy.policy_id == "TEST-001"

    def test_source_path_stored(self):
        sections = parse_policy_sections(SAMPLE_POLICY, source_path="/data/test.md")
        assert all(s.source_path == "/data/test.md" for s in sections)

    def test_content_not_empty_for_leaf_sections(self):
        sections = parse_policy_sections(SAMPLE_POLICY)
        by_id = {s.section_id: s for s in sections}
        assert "eligible" in by_id["TEST-001-S1"].content.lower()

    def test_empty_input(self):
        assert parse_policy_sections("") == []

    def test_no_headings(self):
        assert parse_policy_sections("---\npolicy_id: X\n---\nJust text.") == []


# ---------------------------------------------------------------------------
# PageIndex
# ---------------------------------------------------------------------------


class TestPageIndex:
    @pytest.fixture()
    def index(self, tmp_path: Path) -> PageIndex:
        (tmp_path / "test_policy.md").write_text(SAMPLE_POLICY)
        (tmp_path / "old_policy.md").write_text(SAMPLE_INACTIVE)
        idx = PageIndex()
        idx.load_directory(tmp_path)
        return idx

    def test_load_counts(self, index: PageIndex):
        assert index.section_count > 0
        assert "TEST-001" in index.policy_ids

    def test_search_returns_relevant_sections(self, index: PageIndex):
        results = index.search("eligible employees")
        assert len(results) > 0
        texts = " ".join(s.full_text.lower() for s in results)
        assert "eligible" in texts

    def test_search_active_only(self, index: PageIndex):
        results = index.search("legacy rule", active_only=True)
        policy_ids = {s.policy.policy_id for s in results if s.policy}
        assert "OLD-001" not in policy_ids

    def test_search_includes_inactive(self, index: PageIndex):
        results = index.search("legacy rule", active_only=False)
        policy_ids = {s.policy.policy_id for s in results if s.policy}
        assert "OLD-001" in policy_ids

    def test_effective_date_filter(self, index: PageIndex):
        # Filter to before 2025 — should exclude TEST-001 (effective 2026-01-01)
        results = index.search("eligible", effective_before=date(2025, 1, 1))
        test_ids = {s.policy.policy_id for s in results if s.policy}
        assert "TEST-001" not in test_ids

    def test_get_section_by_id(self, index: PageIndex):
        section = index.get_section("TEST-001-S1")
        assert section is not None
        assert "Eligible" in section.heading

    def test_get_section_missing(self, index: PageIndex):
        assert index.get_section("NOPE-999-S1") is None

    def test_get_policy_sections(self, index: PageIndex):
        sections = index.get_policy_sections("TEST-001")
        assert len(sections) >= 2

    def test_compare_policies(self, index: PageIndex):
        results = index.compare_policies("TEST-001", "OLD-001")
        policy_ids = {s.policy.policy_id for s in results if s.policy}
        assert "TEST-001" in policy_ids
        assert "OLD-001" in policy_ids

    def test_compare_policies_with_topic(self, index: PageIndex):
        results = index.compare_policies("TEST-001", "OLD-001", topic="eligible")
        for s in results:
            assert "eligible" in s.full_text.lower()

    def test_sections_to_evidence(self, index: PageIndex):
        sections = index.search("request process")
        evidence = index.sections_to_evidence(sections)
        assert len(evidence) == len(sections)
        for e in evidence:
            assert e.text
            assert e.policy_id

    def test_load_nonexistent_directory(self):
        idx = PageIndex()
        count = idx.load_directory(Path("/nonexistent"))
        assert count == 0

    def test_top_k_limit(self, index: PageIndex):
        results = index.search("employees", top_k=1)
        assert len(results) <= 1
