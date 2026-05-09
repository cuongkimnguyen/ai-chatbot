"""Session-stateful local tools — ticket state management.

These tools carry per-session mutable state (TicketContext) that MCP servers
cannot hold without a database backing store.  They run in-process within the
Chainlit app and are NOT exposed via any MCP server.

They will be migrated to mcp-ticket with Postgres session storage in Phase 2.
"""
from __future__ import annotations

import json
from typing import Any

try:
    from langchain_core.tools import tool
except Exception:  # pragma: no cover
    class _SimpleTool:
        def __init__(self, func):
            self._func = func
            self.name = func.__name__
            self.description = (func.__doc__ or "").strip()
            self.args_schema = None

        def invoke(self, args: dict[str, Any] | None = None) -> Any:
            return self._func(**(args or {}))

    def tool(func):
        return _SimpleTool(func)

from .tool_registry import TicketContext


def create_local_tools(ticket_ctx: TicketContext) -> list:
    """Return the three session-stateful ticket tools."""

    @tool
    def get_active_ticket_state() -> str:
        """Return the leave ticket fields collected so far in this session."""
        if not ticket_ctx.fields:
            return "No leave ticket in progress. No fields collected yet."
        return json.dumps(ticket_ctx.fields, indent=2)

    @tool
    def update_ticket_state(fields_json: str) -> str:
        """Update the in-progress leave ticket with new field values.

        Args:
            fields_json: A JSON-encoded object of field names to values.
                Example: '{"leave_type": "annual", "start_date": "2026-04-20"}'
        """
        try:
            new_fields = json.loads(fields_json)
        except json.JSONDecodeError as exc:
            return f"Error: fields_json must be valid JSON — {exc}"
        if not isinstance(new_fields, dict):
            return "Error: fields_json must be a JSON object (dict)."
        ticket_ctx.fields.update(new_fields)
        return f"Ticket updated. Current fields:\n{json.dumps(ticket_ctx.fields, indent=2)}"

    @tool
    def clear_ticket_state() -> str:
        """Cancel and clear the current in-progress leave ticket."""
        ticket_ctx.fields.clear()
        return "Leave ticket cleared. Ready to start a new request."

    return [get_active_ticket_state, update_ticket_state, clear_ticket_state]
