"""Ticket MCP server — general tickets and leave tickets."""
from __future__ import annotations
import logging
import os
from mcp.server.fastmcp import FastMCP

logger = logging.getLogger(__name__)


def create_ticket_fn(employee_id: str, ticket_type: str, subject: str, description: str = "") -> str:
    from internal_policy_assistant.tools.ticket_tools import create_ticket_formatted
    return create_ticket_formatted(employee_id, ticket_type, subject, description)


def submit_ticket_fn(employee_id: str, ticket_type: str, subject: str, description: str = "") -> str:
    from internal_policy_assistant.tools.ticket_tools import submit_ticket_formatted
    return submit_ticket_formatted(employee_id, ticket_type, subject, description)


def search_tickets_fn(employee_id: str = "", status: str = "", ticket_type: str = "") -> str:
    from internal_policy_assistant.tools.ticket_tools import search_tickets_formatted
    return search_tickets_formatted(employee_id, status, ticket_type)


def get_ticket_status_fn(ticket_id: str) -> str:
    from internal_policy_assistant.tools.ticket_tools import get_ticket_status_formatted
    return get_ticket_status_formatted(ticket_id)


def create_leave_ticket_fn(
    employee_id: str, leave_type: str, start_date: str, end_date: str, reason: str,
    half_day: bool = False, half_day_period: str | None = None,
    contact_during_leave: str | None = None, manager_name: str | None = None,
) -> str:
    from internal_policy_assistant.schemas.leave_ticket import LeaveTicketRequest
    from internal_policy_assistant.tools.ticketing import create_leave_ticket as _submit
    try:
        request = LeaveTicketRequest(
            employee_id=employee_id, leave_type=leave_type, start_date=start_date,
            end_date=end_date, reason=reason, half_day=half_day,
            half_day_period=half_day_period, contact_during_leave=contact_during_leave,
            manager_name=manager_name,
        )
        response = _submit(request)
    except Exception as exc:
        from internal_policy_assistant.tools.tool_contract import format_result, make_result
        return format_result(make_result(success=False, message=f"Error creating leave ticket: {exc}"))
    return (
        f"Leave ticket created successfully!\nTicket ID: {response.ticket_id}\n"
        f"Status: {response.status}\n{response.summary}"
    )


mcp_server = FastMCP("ticket")


@mcp_server.tool()
def create_ticket(employee_id: str, ticket_type: str, subject: str, description: str = "") -> str:
    """Prepare a general ticket for review. IMPORTANT: Only call submit_ticket after user confirms."""
    return create_ticket_fn(employee_id, ticket_type, subject, description)


@mcp_server.tool()
def submit_ticket(employee_id: str, ticket_type: str, subject: str, description: str = "") -> str:
    """Submit a general ticket after user has explicitly confirmed."""
    return submit_ticket_fn(employee_id, ticket_type, subject, description)


@mcp_server.tool()
def search_tickets(employee_id: str = "", status: str = "", ticket_type: str = "") -> str:
    """Search existing tickets by employee, status, or type."""
    return search_tickets_fn(employee_id, status, ticket_type)


@mcp_server.tool()
def get_ticket_status(ticket_id: str) -> str:
    """Get the current status and details of a specific ticket."""
    return get_ticket_status_fn(ticket_id)


@mcp_server.tool()
def create_leave_ticket(
    employee_id: str, leave_type: str, start_date: str, end_date: str, reason: str,
    half_day: bool = False, half_day_period: str | None = None,
    contact_during_leave: str | None = None, manager_name: str | None = None,
) -> str:
    """Submit a leave ticket after the user has confirmed all details.
    IMPORTANT: Only call this after user explicitly confirms.
    """
    return create_leave_ticket_fn(
        employee_id, leave_type, start_date, end_date, reason,
        half_day, half_day_period, contact_during_leave, manager_name,
    )


if __name__ == "__main__":
    port = int(os.getenv("MCP_TICKET_PORT", "8103"))
    mcp_server.run(transport="sse", host="0.0.0.0", port=port)
