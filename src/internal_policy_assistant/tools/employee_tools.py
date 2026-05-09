"""Employee self-service tools — leave balance and WFH quota lookup.

All data comes from ``demo_repositories`` (DEMO_MODE).  Replace the
repository calls with real HR-API calls when available.
"""

from __future__ import annotations

from internal_policy_assistant.tools import demo_repositories as repo
from internal_policy_assistant.tools.tool_contract import ToolResult, format_result, make_result


def check_leave_balance(employee_id: str) -> ToolResult:
    """Look up remaining leave balance for an employee."""
    emp = repo.get_employee(employee_id)
    if emp is None:
        return make_result(
            success=False,
            message=f"Employee {employee_id} not found.",
        )
    return make_result(
        message=f"Leave balance for {emp['name']} ({employee_id}):",
        data={
            "annual_leave_remaining": emp["annual_leave_total"] - emp["annual_leave_used"],
            "annual_leave_total": emp["annual_leave_total"],
            "sick_leave_remaining": emp["sick_leave_total"] - emp["sick_leave_used"],
            "sick_leave_total": emp["sick_leave_total"],
        },
    )


def check_wfh_quota(employee_id: str) -> ToolResult:
    """Look up remaining WFH days for an employee."""
    emp = repo.get_employee(employee_id)
    if emp is None:
        return make_result(
            success=False,
            message=f"Employee {employee_id} not found.",
        )
    return make_result(
        message=f"WFH quota for {emp['name']} ({employee_id}):",
        data={
            "wfh_remaining": emp["wfh_quota_total"] - emp["wfh_quota_used"],
            "wfh_total": emp["wfh_quota_total"],
            "wfh_used": emp["wfh_quota_used"],
        },
    )


# ---------------------------------------------------------------------------
# Convenience: format for LLM
# ---------------------------------------------------------------------------

def check_leave_balance_formatted(employee_id: str) -> str:
    return format_result(check_leave_balance(employee_id))


def check_wfh_quota_formatted(employee_id: str) -> str:
    return format_result(check_wfh_quota(employee_id))
