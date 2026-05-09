"""Typed tool contract used by all hackathon tool modules.

Every tool returns a ``ToolResult`` dict so the agent, UI, and tests can
rely on a consistent shape.  The ``make_result`` helper constructs one
in a single call; ``format_result`` serialises it to a human-readable
string suitable for the LLM context window.
"""

from __future__ import annotations

import uuid
from typing import Any, TypedDict


class ToolResult(TypedDict, total=False):
    """Standard return type for every tool."""

    success: bool
    data: Any
    message: str
    trace_id: str
    requires_confirmation: bool
    demo_mode: bool


def make_result(
    *,
    success: bool = True,
    data: Any = None,
    message: str = "",
    requires_confirmation: bool = False,
    demo_mode: bool = True,
) -> ToolResult:
    """Build a ``ToolResult`` with a fresh trace_id."""
    return ToolResult(
        success=success,
        data=data,
        message=message,
        trace_id=str(uuid.uuid4())[:8],
        requires_confirmation=requires_confirmation,
        demo_mode=demo_mode,
    )


def format_result(result: ToolResult) -> str:
    """Render a ``ToolResult`` as a compact, LLM-friendly string."""
    parts: list[str] = []

    if result.get("demo_mode"):
        parts.append("[DEMO_MODE]")

    if result.get("requires_confirmation"):
        parts.append("[CONFIRMATION REQUIRED]")

    msg = result.get("message", "")
    if msg:
        parts.append(msg)

    data = result.get("data")
    if data is not None:
        if isinstance(data, list):
            for item in data:
                if isinstance(item, dict):
                    line = " | ".join(f"{k}: {v}" for k, v in item.items())
                    parts.append(f"  - {line}")
                else:
                    parts.append(f"  - {item}")
        elif isinstance(data, dict):
            for k, v in data.items():
                parts.append(f"  {k}: {v}")
        else:
            parts.append(str(data))

    if not result.get("success", True):
        parts.insert(0, "ERROR")

    trace = result.get("trace_id", "")
    if trace:
        parts.append(f"(trace: {trace})")

    return "\n".join(parts)
