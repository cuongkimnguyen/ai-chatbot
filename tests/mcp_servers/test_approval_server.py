"""Unit tests for approval MCP server tool functions."""
import pytest
from internal_policy_assistant.tools.demo_repositories import reset_demo_state
from mcp_servers.approval.server import (
    get_pending_approvals_fn,
    approve_request_fn,
    confirm_approve_fn,
    reject_request_fn,
    confirm_reject_fn,
)


@pytest.fixture(autouse=True)
def _reset_state():
    reset_demo_state()
    yield
    reset_demo_state()


class TestGetPendingApprovals:
    def test_returns_string_for_approver(self):
        result = get_pending_approvals_fn("EMP-003")
        assert isinstance(result, str) and len(result) > 0


class TestApproveRequest:
    def test_returns_confirmation_required(self):
        result = approve_request_fn("APR-001")
        assert "CONFIRMATION REQUIRED" in result

    def test_returns_error_for_unknown_approval(self):
        result = approve_request_fn("APR-999")
        assert "error" in result.lower() or "not found" in result.lower()


class TestConfirmApprove:
    def test_returns_string(self):
        result = confirm_approve_fn("APR-001")
        assert isinstance(result, str) and len(result) > 0


class TestRejectRequest:
    def test_returns_confirmation_required(self):
        result = reject_request_fn("APR-001", "insufficient info")
        assert "CONFIRMATION REQUIRED" in result


class TestConfirmReject:
    def test_returns_string(self):
        result = confirm_reject_fn("APR-001", "insufficient info")
        assert isinstance(result, str) and len(result) > 0
