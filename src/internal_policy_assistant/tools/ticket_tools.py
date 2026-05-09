"""Ticket assistant tools — create, search, status check.

DEMO_MODE: backed by ``demo_repositories`` in-memory store.
"""

from __future__ import annotations

from datetime import datetime, timezone

from internal_policy_assistant.tools import demo_repositories as repo
from internal_policy_assistant.tools.tool_contract import ToolResult, format_result, make_result


def create_ticket(
    employee_id: str,
    ticket_type: str,
    subject: str,
    description: str = "",
) -> ToolResult:
    """Create a general-purpose ticket (IT, HR, security, etc.).

    Returns requires_confirmation=True — agent must confirm with user first.
    """
    emp = repo.get_employee(employee_id)
    emp_name = emp["name"] if emp else employee_id

    return make_result(
        message="Ticket ready for submission. Please confirm.",
        requires_confirmation=True,
        data={
            "employee_id": employee_id,
            "employee_name": emp_name,
            "type": ticket_type,
            "subject": subject,
            "description": description or "(none)",
        },
    )


def submit_ticket(
    employee_id: str,
    ticket_type: str,
    subject: str,
    description: str = "",
) -> ToolResult:
    """Actually submit the ticket after user confirmation."""
    ticket_id = repo.next_ticket_id()
    ticket = {
        "ticket_id": ticket_id,
        "type": ticket_type,
        "employee_id": employee_id,
        "subject": subject,
        "description": description,
        "status": "open",
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    repo.add_ticket(ticket)
    return make_result(
        message=f"Ticket created successfully.",
        data={"ticket_id": ticket_id, "type": ticket_type, "status": "open"},
    )


def search_tickets_tool(
    employee_id: str = "",
    status: str = "",
    ticket_type: str = "",
) -> ToolResult:
    """Search tickets by employee, status, or type."""
    results = repo.search_tickets(
        employee_id=employee_id or None,
        status=status or None,
        ticket_type=ticket_type or None,
    )
    if not results:
        return make_result(message="No tickets found matching the criteria.")
    return make_result(
        message=f"Found {len(results)} ticket(s):",
        data=[
            {
                "ticket_id": t["ticket_id"],
                "type": t["type"],
                "subject": t["subject"],
                "status": t["status"],
            }
            for t in results
        ],
    )


def get_ticket_status(ticket_id: str) -> ToolResult:
    """Get the current status and details of a specific ticket."""
    ticket = repo.get_ticket(ticket_id)
    if ticket is None:
        return make_result(success=False, message=f"Ticket {ticket_id} not found.")
    return make_result(
        message=f"Ticket {ticket_id} details:",
        data={
            "ticket_id": ticket["ticket_id"],
            "type": ticket.get("type", ""),
            "subject": ticket.get("subject", ""),
            "status": ticket.get("status", ""),
            "employee_id": ticket.get("employee_id", ""),
            "created_at": ticket.get("created_at", ""),
        },
    )


# Formatted versions for LLM
def create_ticket_formatted(
    employee_id: str, ticket_type: str, subject: str, description: str = ""
) -> str:
    return format_result(create_ticket(employee_id, ticket_type, subject, description))


def submit_ticket_formatted(
    employee_id: str, ticket_type: str, subject: str, description: str = ""
) -> str:
    return format_result(submit_ticket(employee_id, ticket_type, subject, description))


def search_tickets_formatted(
    employee_id: str = "", status: str = "", ticket_type: str = ""
) -> str:
    return format_result(search_tickets_tool(employee_id, status, ticket_type))


def get_ticket_status_formatted(ticket_id: str) -> str:
    return format_result(get_ticket_status(ticket_id))
