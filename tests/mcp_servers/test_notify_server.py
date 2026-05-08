"""Unit tests for notify MCP server tool functions."""
from mcp_servers.notify.server import (
    check_notifications_fn,
    send_reminder_fn,
    confirm_send_reminder_fn,
)


class TestCheckNotifications:
    def test_returns_string_for_employee(self):
        result = check_notifications_fn("EMP-001")
        assert isinstance(result, str) and len(result) > 0


class TestSendReminder:
    def test_returns_confirmation_required(self):
        result = send_reminder_fn("EMP-001", "Please submit your timesheet.")
        assert "CONFIRMATION REQUIRED" in result
        assert "timesheet" in result


class TestConfirmSendReminder:
    def test_returns_string(self):
        result = confirm_send_reminder_fn("EMP-001", "Please submit your timesheet.")
        assert isinstance(result, str) and len(result) > 0
