"""Tests for tools/admin_tools.py."""

from internal_policy_assistant.tools.admin_tools import list_policies, list_policies_formatted


class TestListPolicies:
    def test_all_policies(self):
        r = list_policies()
        assert r["success"] is True
        assert len(r["data"]) == 5

    def test_active_filter(self):
        r = list_policies(status="active")
        assert r["success"] is True
        assert len(r["data"]) == 3
        assert all(p["status"] == "active" for p in r["data"])

    def test_archived_filter(self):
        r = list_policies(status="archived")
        assert r["success"] is True
        assert len(r["data"]) == 2
        assert all(p["status"] == "archived" for p in r["data"])

    def test_formatted(self):
        text = list_policies_formatted()
        assert "DEMO_MODE" in text
        assert "LEAVE-001" in text
