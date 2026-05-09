"""Tool registry — TicketContext only.

All tool definitions have moved to their respective MCP server packages under
src/mcp_servers/.  Session-stateful ticket-state tools are in
src/internal_policy_assistant/agent/local_tools.py.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class TicketContext:
    """Mutable leave-ticket state shared by local tools within one session."""

    fields: dict[str, Any] = field(default_factory=dict)
