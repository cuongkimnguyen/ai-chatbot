"""Notify MCP server — notifications and reminders."""
from __future__ import annotations
import logging
import os
from mcp.server.fastmcp import FastMCP

logger = logging.getLogger(__name__)


def check_notifications_fn(employee_id: str) -> str:
    from internal_policy_assistant.tools.notification_tools import check_notifications_formatted
    return check_notifications_formatted(employee_id)


def send_reminder_fn(employee_id: str, message: str) -> str:
    from internal_policy_assistant.tools.notification_tools import send_reminder_formatted
    return send_reminder_formatted(employee_id, message)


def confirm_send_reminder_fn(employee_id: str, message: str) -> str:
    from internal_policy_assistant.tools.notification_tools import confirm_send_reminder_formatted
    return confirm_send_reminder_formatted(employee_id, message)


mcp_server = FastMCP("notify")


@mcp_server.tool()
def check_notifications(employee_id: str) -> str:
    """Check unread notifications for an employee (reminders, policy updates, missing docs)."""
    return check_notifications_fn(employee_id)


@mcp_server.tool()
def send_reminder(employee_id: str, message: str) -> str:
    """Prepare to send a reminder. IMPORTANT: Call confirm_send_reminder after user confirms."""
    return send_reminder_fn(employee_id, message)


@mcp_server.tool()
def confirm_send_reminder(employee_id: str, message: str) -> str:
    """Send the reminder after user has explicitly confirmed."""
    return confirm_send_reminder_fn(employee_id, message)


if __name__ == "__main__":
    port = int(os.getenv("MCP_NOTIFY_PORT", "8105"))
    mcp_server.run(transport="sse", host="0.0.0.0", port=port)
