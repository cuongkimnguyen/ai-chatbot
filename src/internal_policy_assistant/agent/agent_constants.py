"""Shared agent constants.

Kept in a standalone module to avoid circular imports between
react_agent.py and mcp_registry.py.
"""

from __future__ import annotations

# ---------------------------------------------------------------------------
# Security: backend-resolved tool registry
# ---------------------------------------------------------------------------

# These tools perform write operations or access employee-specific data.
# Their schemas are shown to the LLM WITHOUT required parameters so the LLM
# can only signal intent (select the tool). The backend resolves the actual
# params from validated AgentState — never from LLM-generated arguments.
BACKEND_RESOLVED_TOOLS: frozenset[str] = frozenset({
    # Employee self-service — employee_id from authenticated session
    "check_leave_balance",
    "check_wfh_quota",
    "check_notifications",
    "get_pending_approvals",
    # Request flow — employee_id from session; action fields from pending_action
    "create_wfh_request",
    "submit_wfh_request",
    # Leave ticket flow — all fields from ticket_ctx (populated via update_ticket_state)
    "create_leave_ticket",
    # General ticket flow
    "create_ticket",
    "submit_ticket",
    # Approval flow — approval_id + reason from pending_action
    "approve_request",
    "confirm_approve",
    "reject_request",
    "confirm_reject",
    # Notification flow
    "send_reminder",
    "confirm_send_reminder",
})
