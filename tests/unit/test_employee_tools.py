"""Tests for tools/employee_tools.py."""

from internal_policy_assistant.tools.employee_tools import (
    check_leave_balance,
    check_leave_balance_formatted,
    check_wfh_quota,
    check_wfh_quota_formatted,
)


class TestCheckLeaveBalance:
    def test_known_employee(self):
        r = check_leave_balance("EMP-001")
        assert r["success"] is True
        assert r["data"]["annual_leave_remaining"] == 10  # 15 - 5
        assert r["data"]["sick_leave_remaining"] == 8  # 10 - 2
        assert r["demo_mode"] is True

    def test_unknown_employee(self):
        r = check_leave_balance("EMP-999")
        assert r["success"] is False
        assert "not found" in r["message"]

    def test_formatted_output(self):
        text = check_leave_balance_formatted("EMP-001")
        assert "DEMO_MODE" in text
        assert "EMP-001" in text


class TestCheckWfhQuota:
    def test_known_employee(self):
        r = check_wfh_quota("EMP-001")
        assert r["success"] is True
        assert r["data"]["wfh_remaining"] == 5  # 8 - 3
        assert r["demo_mode"] is True

    def test_unknown_employee(self):
        r = check_wfh_quota("EMP-999")
        assert r["success"] is False

    def test_formatted_output(self):
        text = check_wfh_quota_formatted("EMP-001")
        assert "DEMO_MODE" in text
