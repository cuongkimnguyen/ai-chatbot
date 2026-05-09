"""Notification assistant tools — check notifications and send reminders.

DEMO_MODE: backed by ``demo_repositories``.
"""

from __future__ import annotations

from internal_policy_assistant.tools import demo_repositories as repo
from internal_policy_assistant.tools.tool_contract import ToolResult, format_result, make_result


def check_notifications(employee_id: str) -> ToolResult:
    """Check unread notifications for an employee."""
    notes = repo.get_notifications(employee_id, unread_only=True)
    if not notes:
        return make_result(message=f"No unread notifications for {employee_id}.")
    return make_result(
        message=f"{len(notes)} unread notification(s):",
        data=[
            {"id": n["id"], "type": n["type"], "message": n["message"]}
            for n in notes
        ],
    )


def send_reminder(employee_id: str, message: str) -> ToolResult:
    """Send a reminder notification to an employee.

    Returns requires_confirmation=True.
    """
    emp = repo.get_employee(employee_id)
    emp_name = emp["name"] if emp else employee_id
    return make_result(
        message=f"Send reminder to {emp_name}: '{message}'? Please confirm.",
        requires_confirmation=True,
        data={"employee_id": employee_id, "employee_name": emp_name, "reminder": message},
    )


def confirm_send_reminder(employee_id: str, message: str) -> ToolResult:
    """Actually send the reminder after confirmation."""
    new_notif = {
        "id": f"NTF-{len(repo.NOTIFICATIONS) + 1:03d}",
        "employee_id": employee_id,
        "type": "reminder",
        "message": message,
        "read": False,
    }
    repo.NOTIFICATIONS.append(new_notif)
    return make_result(
        message=f"Reminder sent to {employee_id}.",
        data={"notification_id": new_notif["id"]},
    )


# Formatted versions
def check_notifications_formatted(employee_id: str) -> str:
    return format_result(check_notifications(employee_id))


def send_reminder_formatted(employee_id: str, message: str) -> str:
    return format_result(send_reminder(employee_id, message))


def confirm_send_reminder_formatted(employee_id: str, message: str) -> str:
    return format_result(confirm_send_reminder(employee_id, message))
