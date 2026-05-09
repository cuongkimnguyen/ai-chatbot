"""Admin console tools — policy listing (DEMO_MODE stub).

Minimal for demo purposes. Expand as needed.
"""

from __future__ import annotations

from internal_policy_assistant.tools import demo_repositories as repo
from internal_policy_assistant.tools.tool_contract import ToolResult, format_result, make_result


def list_policies(status: str = "") -> ToolResult:
    """List all registered policies, optionally filtered by status."""
    policies = repo.list_policies(status=status or None)
    if not policies:
        return make_result(message="No policies found.")
    return make_result(
        message=f"{len(policies)} policy document(s):",
        data=[
            {
                "policy_id": p["policy_id"],
                "title": p["title"],
                "version": p["version"],
                "status": p["status"],
            }
            for p in policies
        ],
    )


def list_policies_formatted(status: str = "") -> str:
    return format_result(list_policies(status))
