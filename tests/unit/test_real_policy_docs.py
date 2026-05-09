from __future__ import annotations

from pathlib import Path

from internal_policy_assistant.infrastructure.pageindex import PageIndex


REAL_POLICY_DIR = Path(__file__).resolve().parents[2] / "data" / "policies"


def test_real_policy_docs_have_meaningful_section_count():
    idx = PageIndex()
    count = idx.load_directory(REAL_POLICY_DIR)
    assert count >= 25


def test_real_policy_docs_include_archived_versions_but_default_search_prefers_active():
    idx = PageIndex()
    idx.load_directory(REAL_POLICY_DIR)
    results = idx.search("WFH quota request")
    assert results
    assert all(section.policy and section.policy.status == "active" for section in results)


def test_real_policy_docs_support_security_search():
    idx = PageIndex()
    idx.load_directory(REAL_POLICY_DIR)
    results = idx.search("confidential data public AI services")
    assert any(section.policy and section.policy.policy_id == "SEC-001" for section in results)
