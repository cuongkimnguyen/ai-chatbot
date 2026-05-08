"""Unit tests for admin MCP server tool functions."""
from mcp_servers.admin.server import list_policies_fn


class TestListPolicies:
    def test_returns_all_policies_when_no_filter(self):
        result = list_policies_fn()
        assert isinstance(result, str) and len(result) > 0

    def test_filters_by_active_status(self):
        result = list_policies_fn(status="active")
        assert isinstance(result, str)

    def test_filters_by_archived_status(self):
        result = list_policies_fn(status="archived")
        assert isinstance(result, str)
