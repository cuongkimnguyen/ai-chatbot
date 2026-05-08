"""Employee MCP server — leave balance, WFH quota, WFH request."""
from __future__ import annotations
import logging
import os
from typing import Any
from mcp.server.fastmcp import FastMCP

logger = logging.getLogger(__name__)


def _get_employee(employee_id: str) -> dict | None:
    from internal_policy_assistant.tools import demo_repositories as repo
    return repo.get_employee(employee_id)


def check_leave_balance_fn(employee_id: str) -> str:
    from internal_policy_assistant.tools.tool_contract import format_result, make_result
    emp = _get_employee(employee_id)
    if emp is None:
        return format_result(make_result(success=False, message=f"Employee {employee_id} not found."))
    return format_result(make_result(
        message=f"Leave balance for {emp['name']} ({employee_id}):",
        data={
            "annual_leave_remaining": emp["annual_leave_total"] - emp["annual_leave_used"],
            "annual_leave_total": emp["annual_leave_total"],
            "sick_leave_remaining": emp["sick_leave_total"] - emp["sick_leave_used"],
            "sick_leave_total": emp["sick_leave_total"],
        },
    ))


def check_wfh_quota_fn(employee_id: str) -> str:
    from internal_policy_assistant.tools.tool_contract import format_result, make_result
    emp = _get_employee(employee_id)
    if emp is None:
        return format_result(make_result(success=False, message=f"Employee {employee_id} not found."))
    return format_result(make_result(
        message=f"WFH quota for {emp['name']} ({employee_id}):",
        data={
            "wfh_remaining": emp["wfh_quota_total"] - emp["wfh_quota_used"],
            "wfh_total": emp["wfh_quota_total"],
            "wfh_used": emp["wfh_quota_used"],
        },
    ))


def create_wfh_request_fn(employee_id: str, date: str, reason: str, contact_availability: str = "") -> str:
    from internal_policy_assistant.tools.request_tools import create_wfh_request_formatted
    return create_wfh_request_formatted(employee_id, date, reason, contact_availability)


def submit_wfh_request_fn(employee_id: str, date: str, reason: str, contact_availability: str = "") -> str:
    from internal_policy_assistant.tools.request_tools import submit_wfh_request_formatted
    return submit_wfh_request_formatted(employee_id, date, reason, contact_availability)


mcp_server = FastMCP("employee")


@mcp_server.tool()
def check_leave_balance(employee_id: str) -> str:
    """Check the remaining leave balance (annual + sick) for an employee."""
    return check_leave_balance_fn(employee_id)


@mcp_server.tool()
def check_wfh_quota(employee_id: str) -> str:
    """Check the remaining work-from-home days for an employee."""
    return check_wfh_quota_fn(employee_id)


@mcp_server.tool()
def create_wfh_request(employee_id: str, date: str, reason: str, contact_availability: str = "") -> str:
    """Prepare a WFH request for review. IMPORTANT: Only call submit_wfh_request after user confirms."""
    return create_wfh_request_fn(employee_id, date, reason, contact_availability)


@mcp_server.tool()
def submit_wfh_request(employee_id: str, date: str, reason: str, contact_availability: str = "") -> str:
    """Submit the WFH request after user has explicitly confirmed."""
    return submit_wfh_request_fn(employee_id, date, reason, contact_availability)


if __name__ == "__main__":
    port = int(os.getenv("MCP_EMPLOYEE_PORT", "8102"))
    mcp_server.run(transport="sse", host="0.0.0.0", port=port)
