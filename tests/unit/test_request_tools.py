"""Tests for tools/request_tools.py."""

from internal_policy_assistant.tools.request_tools import (
    create_wfh_request,
    submit_wfh_request,
)


class TestCreateWfhRequest:
    def test_valid_request(self):
        r = create_wfh_request("EMP-001", "2026-05-01", "Doctor appointment")
        assert r["success"] is True
        assert r["requires_confirmation"] is True
        assert r["data"]["employee_id"] == "EMP-001"
        assert r["data"]["date"] == "2026-05-01"

    def test_unknown_employee(self):
        r = create_wfh_request("EMP-999", "2026-05-01", "reason")
        assert r["success"] is False
        assert "not found" in r["message"]

    def test_no_quota(self):
        # Temporarily exhaust quota
        from internal_policy_assistant.tools import demo_repositories as repo

        emp = repo.EMPLOYEES["EMP-002"]
        original_used = emp["wfh_quota_used"]
        emp["wfh_quota_used"] = emp["wfh_quota_total"]
        try:
            r = create_wfh_request("EMP-002", "2026-05-01", "reason")
            assert r["success"] is False
            assert "no remaining" in r["message"].lower()
        finally:
            emp["wfh_quota_used"] = original_used


class TestSubmitWfhRequest:
    def test_submit_creates_ticket(self):
        r = submit_wfh_request("EMP-001", "2026-05-02", "Focus day")
        assert r["success"] is True
        assert r["data"]["ticket_id"].startswith("TK-")
        assert r["data"]["status"] == "pending_approval"

    def test_submit_unknown_employee(self):
        r = submit_wfh_request("EMP-999", "2026-05-02", "reason")
        assert r["success"] is False
