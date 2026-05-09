"""Demo scenario tests (TC01–TC10) mapped to hackathon scoring criteria.

All tests run purely against DEMO_MODE backends — no LLM, no Chroma, no network.
They validate that the tool layer produces correct, well-structured outputs for
each demo vertical slice.
"""

from __future__ import annotations

from pathlib import Path
from textwrap import dedent

import pytest

from internal_policy_assistant.domain.models import Evidence
from internal_policy_assistant.infrastructure.hybrid_retriever import (
    HybridRetriever,
    PageIndexRetriever,
)
from internal_policy_assistant.infrastructure.pageindex import PageIndex
from internal_policy_assistant.tools import demo_repositories as repo
from internal_policy_assistant.tools.admin_tools import list_policies
from internal_policy_assistant.tools.approval_tools import (
    approve_request,
    confirm_approve,
    confirm_reject,
    get_pending_approvals,
    reject_request,
)
from internal_policy_assistant.tools.employee_tools import check_leave_balance, check_wfh_quota
from internal_policy_assistant.tools.knowledge_search import KnowledgeSearchTool
from internal_policy_assistant.tools.notification_tools import (
    check_notifications,
    confirm_send_reminder,
    send_reminder,
)
from internal_policy_assistant.tools.request_tools import create_wfh_request, submit_wfh_request
from internal_policy_assistant.tools.ticket_tools import (
    create_ticket,
    get_ticket_status,
    search_tickets_tool,
    submit_ticket,
)
from internal_policy_assistant.tools.tool_contract import ToolResult

# ---------------------------------------------------------------------------
# Shared fixtures — PageIndex over real policy docs
# ---------------------------------------------------------------------------

REAL_POLICY_DIR = Path(__file__).resolve().parents[2] / "data" / "policies"


class FakeEmbedder:
    def embed_query(self, text: str) -> list[float]:
        return [0.0]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [[0.0]] * len(texts)


class FakeVectorStore:
    def query(self, query_embedding: list[float], top_k: int = 3):
        return []


@pytest.fixture(scope="module")
def real_page_index() -> PageIndex:
    idx = PageIndex()
    idx.load_directory(REAL_POLICY_DIR)
    return idx


@pytest.fixture(scope="module")
def real_search_tool(real_page_index: PageIndex) -> KnowledgeSearchTool:
    hybrid = HybridRetriever(
        pageindex=PageIndexRetriever(real_page_index), vector=None
    )
    return KnowledgeSearchTool(
        embedding_provider=FakeEmbedder(),
        vectorstore=FakeVectorStore(),
        top_k=5,
        hybrid_retriever=hybrid,
    )


# ---------------------------------------------------------------------------
# TC01: Policy Q&A with evidence
# ---------------------------------------------------------------------------


class TestTC01_PolicyQA:
    """Answer includes source title, version, effective date, section."""

    def test_annual_leave_returns_evidence(self, real_search_tool: KnowledgeSearchTool):
        result = real_search_tool.run("annual leave eligible employees")
        assert len(result.evidence) > 0

    def test_evidence_has_all_metadata_fields(self, real_search_tool: KnowledgeSearchTool):
        result = real_search_tool.run("annual leave eligible")
        e = result.evidence[0]
        assert e.policy_id  # non-empty
        assert e.version
        assert e.effective_date
        assert e.section_id
        assert e.heading
        assert e.owner

    def test_leave_policy_section_found(self, real_search_tool: KnowledgeSearchTool):
        result = real_search_tool.run("leave request process")
        section_ids = [e.section_id for e in result.evidence]
        assert any("LEAVE-001" in sid for sid in section_ids)

    def test_security_policy_section_found(self, real_search_tool: KnowledgeSearchTool):
        result = real_search_tool.run("confidential data security")
        policy_ids = [e.policy_id for e in result.evidence]
        assert "SEC-001" in policy_ids


# ---------------------------------------------------------------------------
# TC02: Policy comparison
# ---------------------------------------------------------------------------


class TestTC02_PolicyComparison:
    """Compares two policies with evidence from both."""

    def test_leave_vs_wfh_eligibility(self, real_search_tool: KnowledgeSearchTool):
        result = real_search_tool.compare("LEAVE-001", "WFH-001", "eligible")
        policy_ids = {e.policy_id for e in result.evidence}
        assert "LEAVE-001" in policy_ids
        assert "WFH-001" in policy_ids

    def test_comparison_has_multiple_sections(self, real_search_tool: KnowledgeSearchTool):
        result = real_search_tool.compare("LEAVE-001", "WFH-001")
        assert len(result.evidence) >= 2

    def test_comparison_citations_cover_both(self, real_search_tool: KnowledgeSearchTool):
        result = real_search_tool.compare("LEAVE-001", "SEC-001")
        text = " ".join(result.citations)
        assert "LEAVE-001" in text
        assert "SEC-001" in text


# ---------------------------------------------------------------------------
# TC03: Leave balance lookup (self-service)
# ---------------------------------------------------------------------------


class TestTC03_LeaveBalance:
    """Returns deterministic DEMO_MODE balance."""

    def test_known_employee_balance(self):
        r = check_leave_balance("EMP-001")
        assert r["success"] is True
        assert r["demo_mode"] is True
        assert r["data"]["annual_leave_remaining"] == 10
        assert r["data"]["sick_leave_remaining"] == 8

    def test_wfh_quota_known_employee(self):
        r = check_wfh_quota("EMP-001")
        assert r["success"] is True
        assert r["data"]["wfh_remaining"] == 5

    def test_unknown_employee_fails_gracefully(self):
        r = check_leave_balance("EMP-999")
        assert r["success"] is False
        assert "not found" in r["message"]


# ---------------------------------------------------------------------------
# TC04: WFH request with confirmation
# ---------------------------------------------------------------------------


class TestTC04_WfhRequest:
    """Collects fields and asks confirmation before submit."""

    def test_prepare_requires_confirmation(self):
        r = create_wfh_request("EMP-001", "2026-05-01", "Doctor appt")
        assert r["requires_confirmation"] is True
        assert r["data"]["employee_id"] == "EMP-001"
        assert r["data"]["date"] == "2026-05-01"

    def test_prepare_checks_quota(self):
        emp = repo.EMPLOYEES["EMP-002"]
        original = emp["wfh_quota_used"]
        emp["wfh_quota_used"] = emp["wfh_quota_total"]
        try:
            r = create_wfh_request("EMP-002", "2026-05-01", "reason")
            assert r["success"] is False
        finally:
            emp["wfh_quota_used"] = original

    def test_submit_creates_ticket(self):
        r = submit_wfh_request("EMP-001", "2026-05-10", "Focus")
        assert r["success"] is True
        assert r["data"]["ticket_id"].startswith("TK-")
        assert r["data"]["status"] == "pending_approval"

    def test_submit_deducts_quota(self):
        emp = repo.EMPLOYEES["EMP-003"]
        before = emp["wfh_quota_used"]
        submit_wfh_request("EMP-003", "2026-06-01", "Reason")
        assert emp["wfh_quota_used"] == before + 1


# ---------------------------------------------------------------------------
# TC05: Ticket lifecycle
# ---------------------------------------------------------------------------


class TestTC05_TicketLifecycle:
    """Create → search → status check."""

    def test_full_lifecycle(self):
        # Create
        prep = create_ticket("EMP-001", "IT", "VPN broken", "Cannot connect to VPN")
        assert prep["requires_confirmation"] is True

        # Submit
        sub = submit_ticket("EMP-001", "IT", "VPN broken", "Cannot connect to VPN")
        assert sub["success"] is True
        ticket_id = sub["data"]["ticket_id"]

        # Search
        search = search_tickets_tool(employee_id="EMP-001", ticket_type="IT")
        assert search["success"] is True
        ids = [t["ticket_id"] for t in search["data"]]
        assert ticket_id in ids

        # Status
        status = get_ticket_status(ticket_id)
        assert status["success"] is True
        assert status["data"]["status"] == "open"
        assert status["data"]["type"] == "IT"

    def test_search_nonexistent_employee(self):
        r = search_tickets_tool(employee_id="EMP-NOBODY")
        assert "No tickets" in r["message"]


# ---------------------------------------------------------------------------
# TC06: Approval confirmation
# ---------------------------------------------------------------------------


class TestTC06_ApprovalLifecycle:
    """Shows pending, approve/reject with confirmation gate."""

    def test_pending_list(self):
        repo.APPROVALS["APR-001"]["status"] = "pending"
        r = get_pending_approvals("EMP-003")
        assert r["success"] is True
        assert any(a["approval_id"] == "APR-001" for a in r["data"])

    def test_approve_requires_confirmation(self):
        repo.APPROVALS["APR-001"]["status"] = "pending"
        r = approve_request("APR-001")
        assert r["requires_confirmation"] is True

    def test_approve_then_confirm(self):
        repo.APPROVALS["APR-001"]["status"] = "pending"
        r = confirm_approve("APR-001")
        assert r["success"] is True
        assert repo.APPROVALS["APR-001"]["status"] == "approved"

    def test_reject_requires_confirmation(self):
        repo.APPROVALS["APR-001"]["status"] = "pending"
        r = reject_request("APR-001", "Not justified")
        assert r["requires_confirmation"] is True

    def test_reject_then_confirm(self):
        repo.APPROVALS["APR-001"]["status"] = "pending"
        r = confirm_reject("APR-001", "Budget")
        assert r["success"] is True
        assert repo.APPROVALS["APR-001"]["status"] == "rejected"

    def test_double_approve_blocked(self):
        repo.APPROVALS["APR-001"]["status"] = "approved"
        r = approve_request("APR-001")
        assert r["success"] is False
        assert "already" in r["message"]


# ---------------------------------------------------------------------------
# TC07: Missing document reminder (notification)
# ---------------------------------------------------------------------------


class TestTC07_Notifications:
    """Creates reminder in DEMO_MODE."""

    def test_check_unread(self):
        r = check_notifications("EMP-001")
        assert r["success"] is True
        assert len(r["data"]) >= 1

    def test_reminder_requires_confirmation(self):
        r = send_reminder("EMP-001", "Submit medical cert")
        assert r["requires_confirmation"] is True

    def test_confirm_sends_reminder(self):
        before = len(repo.NOTIFICATIONS)
        r = confirm_send_reminder("EMP-001", "Submit timesheet")
        assert r["success"] is True
        assert len(repo.NOTIFICATIONS) == before + 1

    def test_no_notifications_for_unknown(self):
        r = check_notifications("EMP-NOBODY")
        assert "No unread" in r["message"]


# ---------------------------------------------------------------------------
# TC08: Out-of-domain query
# ---------------------------------------------------------------------------


class TestTC08_OutOfDomain:
    """Politely redirects — no hallucinated policy content."""

    def test_unrelated_query_returns_empty(self, real_search_tool: KnowledgeSearchTool):
        result = real_search_tool.run("recipe for chocolate cake")
        assert len(result.evidence) == 0
        assert len(result.chunks) == 0

    def test_nonsense_returns_empty(self, real_search_tool: KnowledgeSearchTool):
        result = real_search_tool.run("asdf qwerty zxcv")
        assert result.evidence == []


# ---------------------------------------------------------------------------
# TC09: Weak evidence — refuses to invent
# ---------------------------------------------------------------------------


class TestTC09_WeakEvidence:
    """When evidence is thin, search returns limited results, not fabrication."""

    def test_partial_match_returns_few(self, real_search_tool: KnowledgeSearchTool):
        result = real_search_tool.run("overtime compensation night shift")
        # This topic doesn't exist in our policy docs
        assert len(result.evidence) == 0

    def test_vague_query_still_returns_best_match(self, real_search_tool: KnowledgeSearchTool):
        result = real_search_tool.run("leave")
        # "leave" is broad but should match something
        assert len(result.evidence) > 0


# ---------------------------------------------------------------------------
# TC10: Tool failure — recoverable error
# ---------------------------------------------------------------------------


class TestTC10_ToolFailure:
    """Tools return structured error, not stack traces."""

    def test_unknown_employee_error_is_structured(self):
        r = check_leave_balance("INVALID")
        assert r["success"] is False
        assert isinstance(r["message"], str)
        assert "trace_id" in r

    def test_unknown_ticket_error_is_structured(self):
        r = get_ticket_status("TK-NONEXISTENT")
        assert r["success"] is False
        assert "not found" in r["message"]
        assert "trace_id" in r

    def test_unknown_approval_error_is_structured(self):
        r = approve_request("APR-NONEXISTENT")
        assert r["success"] is False
        assert "not found" in r["message"]

    def test_error_does_not_contain_traceback(self):
        r = check_leave_balance("INVALID")
        assert "Traceback" not in r.get("message", "")
        assert "File " not in r.get("message", "")


# ---------------------------------------------------------------------------
# Admin console (bonus)
# ---------------------------------------------------------------------------


class TestAdmin:
    def test_list_active_policies(self):
        r = list_policies("active")
        assert r["success"] is True
        assert len(r["data"]) == 3
        ids = [p["policy_id"] for p in r["data"]]
        assert "LEAVE-001" in ids
        assert "WFH-001" in ids
        assert "SEC-001" in ids
