"""Tests for tools/approval_tools.py."""

from internal_policy_assistant.tools import demo_repositories as repo
from internal_policy_assistant.tools.approval_tools import (
    approve_request,
    confirm_approve,
    confirm_reject,
    get_pending_approvals,
    reject_request,
)


class TestGetPendingApprovals:
    def test_has_pending(self):
        r = get_pending_approvals("EMP-003")
        assert r["success"] is True
        assert len(r["data"]) >= 1
        assert r["data"][0]["approval_id"] == "APR-001"

    def test_no_pending(self):
        r = get_pending_approvals("EMP-001")
        assert "No pending" in r["message"]


class TestApproveRequest:
    def test_prepare_approve(self):
        # Ensure APR-001 is pending
        repo.APPROVALS["APR-001"]["status"] = "pending"
        r = approve_request("APR-001")
        assert r["requires_confirmation"] is True
        assert r["data"]["action"] == "approve"

    def test_already_approved(self):
        repo.APPROVALS["APR-002"]["status"] = "approved"
        r = approve_request("APR-002")
        assert r["success"] is False
        assert "already" in r["message"]

    def test_not_found(self):
        r = approve_request("APR-999")
        assert r["success"] is False


class TestConfirmApprove:
    def test_execute(self):
        repo.APPROVALS["APR-001"]["status"] = "pending"
        r = confirm_approve("APR-001")
        assert r["success"] is True
        assert r["data"]["new_status"] == "approved"
        assert repo.APPROVALS["APR-001"]["status"] == "approved"


class TestRejectRequest:
    def test_prepare_reject(self):
        repo.APPROVALS["APR-001"]["status"] = "pending"
        r = reject_request("APR-001", "Budget issue")
        assert r["requires_confirmation"] is True
        assert r["data"]["action"] == "reject"
        assert r["data"]["reason"] == "Budget issue"


class TestConfirmReject:
    def test_execute(self):
        repo.APPROVALS["APR-001"]["status"] = "pending"
        r = confirm_reject("APR-001", "Budget issue")
        assert r["success"] is True
        assert r["data"]["new_status"] == "rejected"
        assert repo.APPROVALS["APR-001"]["status"] == "rejected"

    def test_not_found(self):
        r = confirm_reject("APR-999")
        assert r["success"] is False
