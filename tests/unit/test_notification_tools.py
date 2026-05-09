"""Tests for tools/notification_tools.py."""

from internal_policy_assistant.tools.notification_tools import (
    check_notifications,
    confirm_send_reminder,
    send_reminder,
)


class TestCheckNotifications:
    def test_has_notifications(self):
        r = check_notifications("EMP-001")
        assert r["success"] is True
        assert len(r["data"]) >= 1

    def test_no_notifications(self):
        r = check_notifications("EMP-999")
        assert "No unread" in r["message"]


class TestSendReminder:
    def test_prepare_reminder(self):
        r = send_reminder("EMP-001", "Please submit your timesheet")
        assert r["requires_confirmation"] is True
        assert "Alice" in r["message"]

    def test_unknown_employee_uses_id(self):
        r = send_reminder("EMP-999", "Test")
        assert r["requires_confirmation"] is True
        assert "EMP-999" in r["message"]


class TestConfirmSendReminder:
    def test_creates_notification(self):
        from internal_policy_assistant.tools import demo_repositories as repo

        before = len(repo.NOTIFICATIONS)
        r = confirm_send_reminder("EMP-001", "Timesheet reminder")
        assert r["success"] is True
        assert len(repo.NOTIFICATIONS) == before + 1
        assert repo.NOTIFICATIONS[-1]["type"] == "reminder"
