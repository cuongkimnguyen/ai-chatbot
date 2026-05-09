"""Approval assistant tools — list pending, approve, reject.

Write actions (approve/reject) require explicit user confirmation.
DEMO_MODE: backed by ``demo_repositories``.
"""

from __future__ import annotations

from internal_policy_assistant.tools import demo_repositories as repo
from internal_policy_assistant.tools.tool_contract import ToolResult, format_result, make_result


def get_pending_approvals(approver_id: str) -> ToolResult:
    """List all pending approvals assigned to a given approver."""
    pending = repo.get_pending_approvals(approver_id)
    if not pending:
        return make_result(message=f"No pending approvals for {approver_id}.")
    return make_result(
        message=f"{len(pending)} pending approval(s):",
        data=[
            {
                "approval_id": a["approval_id"],
                "type": a["type"],
                "requester": a["requester"],
                "summary": a["summary"],
            }
            for a in pending
        ],
    )


def approve_request(approval_id: str) -> ToolResult:
    """Approve a pending request. Returns requires_confirmation=True."""
    entry = repo.APPROVALS.get(approval_id)
    if entry is None:
        return make_result(success=False, message=f"Approval {approval_id} not found.")
    if entry["status"] != "pending":
        return make_result(
            success=False,
            message=f"Approval {approval_id} is already '{entry['status']}', cannot approve.",
        )
    return make_result(
        message=f"Approve '{entry['summary']}'? Please confirm.",
        requires_confirmation=True,
        data={"approval_id": approval_id, "action": "approve", "summary": entry["summary"]},
    )


def confirm_approve(approval_id: str) -> ToolResult:
    """Execute the approval after user confirmation."""
    updated = repo.set_approval_status(approval_id, "approved")
    if updated is None:
        return make_result(success=False, message=f"Approval {approval_id} not found.")
    # Also update the linked ticket status
    ticket = repo.get_ticket(updated.get("ticket_id", ""))
    if ticket:
        ticket["status"] = "approved"
    return make_result(
        message=f"Approval {approval_id} approved.",
        data={"approval_id": approval_id, "new_status": "approved"},
    )


def reject_request(approval_id: str, reason: str = "") -> ToolResult:
    """Reject a pending request. Returns requires_confirmation=True."""
    entry = repo.APPROVALS.get(approval_id)
    if entry is None:
        return make_result(success=False, message=f"Approval {approval_id} not found.")
    if entry["status"] != "pending":
        return make_result(
            success=False,
            message=f"Approval {approval_id} is already '{entry['status']}', cannot reject.",
        )
    return make_result(
        message=f"Reject '{entry['summary']}'? Reason: {reason or '(none)'}. Please confirm.",
        requires_confirmation=True,
        data={
            "approval_id": approval_id,
            "action": "reject",
            "reason": reason,
            "summary": entry["summary"],
        },
    )


def confirm_reject(approval_id: str, reason: str = "") -> ToolResult:
    """Execute the rejection after user confirmation."""
    updated = repo.set_approval_status(approval_id, "rejected")
    if updated is None:
        return make_result(success=False, message=f"Approval {approval_id} not found.")
    ticket = repo.get_ticket(updated.get("ticket_id", ""))
    if ticket:
        ticket["status"] = "rejected"
    return make_result(
        message=f"Approval {approval_id} rejected.",
        data={"approval_id": approval_id, "new_status": "rejected", "reason": reason},
    )


# Formatted versions for LLM
def get_pending_approvals_formatted(approver_id: str) -> str:
    return format_result(get_pending_approvals(approver_id))


def approve_request_formatted(approval_id: str) -> str:
    return format_result(approve_request(approval_id))


def confirm_approve_formatted(approval_id: str) -> str:
    return format_result(confirm_approve(approval_id))


def reject_request_formatted(approval_id: str, reason: str = "") -> str:
    return format_result(reject_request(approval_id, reason))


def confirm_reject_formatted(approval_id: str, reason: str = "") -> str:
    return format_result(confirm_reject(approval_id, reason))
