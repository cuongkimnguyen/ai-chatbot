"""Unit tests for employee MCP server tool functions."""
from unittest.mock import MagicMock, patch
import pytest

from mcp_servers.employee.server import (
    check_leave_balance_fn,
    check_wfh_quota_fn,
    create_wfh_request_fn,
    submit_wfh_request_fn,
)


class TestCheckLeaveBalance:
    def test_returns_balance_for_known_employee(self):
        with patch(
            "mcp_servers.employee.server._get_employee",
            return_value={
                "name": "Alice",
                "annual_leave_total": 20,
                "annual_leave_used": 5,
                "sick_leave_total": 10,
                "sick_leave_used": 2,
            },
        ):
            result = check_leave_balance_fn("EMP-001")
        assert "annual_leave_remaining: 15" in result
        assert "sick_leave_remaining: 8" in result

    def test_returns_error_for_unknown_employee(self):
        with patch("mcp_servers.employee.server._get_employee", return_value=None):
            result = check_leave_balance_fn("EMP-999")
        assert "not found" in result.lower()


class TestCheckWfhQuota:
    def test_returns_quota_for_known_employee(self):
        with patch(
            "mcp_servers.employee.server._get_employee",
            return_value={"name": "Bob", "wfh_quota_total": 8, "wfh_quota_used": 3},
        ):
            result = check_wfh_quota_fn("EMP-002")
        assert "wfh_remaining: 5" in result

    def test_returns_error_for_unknown_employee(self):
        with patch("mcp_servers.employee.server._get_employee", return_value=None):
            result = check_wfh_quota_fn("EMP-999")
        assert "not found" in result.lower()


class TestCreateWfhRequest:
    def test_returns_confirmation_required(self):
        result = create_wfh_request_fn("EMP-001", "2026-05-15", "dentist appointment")
        assert "CONFIRMATION REQUIRED" in result
        assert "2026-05-15" in result

    def test_includes_contact_availability_when_provided(self):
        result = create_wfh_request_fn("EMP-001", "2026-05-15", "focus work", contact_availability="Slack")
        assert "Slack" in result


class TestSubmitWfhRequest:
    def test_returns_success_or_ticket_id(self):
        result = submit_wfh_request_fn("EMP-001", "2026-05-15", "dentist appointment")
        assert "WFH" in result or "submitted" in result.lower() or "success" in result.lower()
