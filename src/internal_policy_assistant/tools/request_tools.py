"""Request assistant tools — WFH request creation.

Write actions require explicit user confirmation (requires_confirmation=True).
"""

from __future__ import annotations

from datetime import datetime, timezone

from internal_policy_assistant.tools import demo_repositories as repo
from internal_policy_assistant.tools.tool_contract import ToolResult, format_result, make_result


def create_wfh_request(
    employee_id: str,
    date: str,
    reason: str,
    contact_availability: str = "",
) -> ToolResult:
    """Create a WFH request ticket.

    Returns requires_confirmation=True so the agent must ask the user
    to confirm before actually submitting.
    """
    emp = repo.get_employee(employee_id)
    if emp is None:
        return make_result(success=False, message=f"Employee {employee_id} not found.")

    remaining = emp["wfh_quota_total"] - emp["wfh_quota_used"]
    if remaining <= 0:
        return make_result(
            success=False,
            message=f"{emp['name']} has no remaining WFH days (quota: {emp['wfh_quota_total']}, used: {emp['wfh_quota_used']}).",
        )

    return make_result(
        message="WFH request ready for submission. Please confirm.",
        requires_confirmation=True,
        data={
            "employee_id": employee_id,
            "employee_name": emp["name"],
            "date": date,
            "reason": reason,
            "contact_availability": contact_availability or "N/A",
            "manager": emp["manager"],
            "wfh_remaining_after": remaining - 1,
        },
    )


def submit_wfh_request(
    employee_id: str,
    date: str,
    reason: str,
    contact_availability: str = "",
) -> ToolResult:
    """Actually submit the WFH request after user confirmation."""
    emp = repo.get_employee(employee_id)
    if emp is None:
        return make_result(success=False, message=f"Employee {employee_id} not found.")

    ticket_id = repo.next_ticket_id()
    ticket = {
        "ticket_id": ticket_id,
        "type": "WFH",
        "employee_id": employee_id,
        "subject": f"WFH request for {date} by {emp['name']}",
        "status": "pending_approval",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "date": date,
        "reason": reason,
        "contact_availability": contact_availability,
    }
    repo.add_ticket(ticket)

    # Deduct quota in demo
    emp["wfh_quota_used"] += 1

    return make_result(
        message=f"WFH request submitted successfully.",
        data={
            "ticket_id": ticket_id,
            "status": "pending_approval",
            "date": date,
            "manager": emp["manager"],
        },
    )


# Formatted versions for LLM
def create_wfh_request_formatted(
    employee_id: str, date: str, reason: str, contact_availability: str = ""
) -> str:
    return format_result(create_wfh_request(employee_id, date, reason, contact_availability))


def submit_wfh_request_formatted(
    employee_id: str, date: str, reason: str, contact_availability: str = ""
) -> str:
    return format_result(submit_wfh_request(employee_id, date, reason, contact_availability))
