"""Approval MCP server — pending approvals, approve, reject."""
from __future__ import annotations
import logging
import os
from mcp.server.fastmcp import FastMCP

logger = logging.getLogger(__name__)


def get_pending_approvals_fn(approver_id: str) -> str:
    from internal_policy_assistant.tools.approval_tools import get_pending_approvals_formatted
    return get_pending_approvals_formatted(approver_id)


def approve_request_fn(approval_id: str) -> str:
    from internal_policy_assistant.tools.approval_tools import approve_request_formatted
    return approve_request_formatted(approval_id)


def confirm_approve_fn(approval_id: str) -> str:
    from internal_policy_assistant.tools.approval_tools import confirm_approve_formatted
    return confirm_approve_formatted(approval_id)


def reject_request_fn(approval_id: str, reason: str = "") -> str:
    from internal_policy_assistant.tools.approval_tools import reject_request_formatted
    return reject_request_formatted(approval_id, reason)


def confirm_reject_fn(approval_id: str, reason: str = "") -> str:
    from internal_policy_assistant.tools.approval_tools import confirm_reject_formatted
    return confirm_reject_formatted(approval_id, reason)


mcp_server = FastMCP("approval")


@mcp_server.tool()
def get_pending_approvals(approver_id: str) -> str:
    """List all pending approvals assigned to a given approver/manager."""
    return get_pending_approvals_fn(approver_id)


@mcp_server.tool()
def approve_request(approval_id: str) -> str:
    """Prepare to approve a pending request. IMPORTANT: Call confirm_approve after user confirms."""
    return approve_request_fn(approval_id)


@mcp_server.tool()
def confirm_approve(approval_id: str) -> str:
    """Execute the approval after user has explicitly confirmed."""
    return confirm_approve_fn(approval_id)


@mcp_server.tool()
def reject_request(approval_id: str, reason: str = "") -> str:
    """Prepare to reject a pending request. IMPORTANT: Call confirm_reject after user confirms."""
    return reject_request_fn(approval_id, reason)


@mcp_server.tool()
def confirm_reject(approval_id: str, reason: str = "") -> str:
    """Execute the rejection after user has explicitly confirmed."""
    return confirm_reject_fn(approval_id, reason)


if __name__ == "__main__":
    port = int(os.getenv("MCP_APPROVAL_PORT", "8104"))
    mcp_server.run(transport="sse", host="0.0.0.0", port=port)
