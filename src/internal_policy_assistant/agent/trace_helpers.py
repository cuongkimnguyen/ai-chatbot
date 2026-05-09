"""Helper functions for generating concise, demo-friendly trace summaries.

Design principle: summaries are DERIVED from tool names and arguments — they
are never raw LLM chain-of-thought.  This makes them deterministic, readable,
and safe to display on screen during a live demo.
"""

from __future__ import annotations

import json
from typing import Any

from .agent_state import AgentState

# Maximum characters to show for any single field value in trace output.
_MAX_VALUE_LEN = 80
_MAX_RESULT_LEN = 200

# Required leave ticket fields (used to detect missing ones).
_REQUIRED_TICKET_FIELDS = {
    "employee_id",
    "leave_type",
    "start_date",
    "end_date",
    "reason",
}


# ---------------------------------------------------------------------------
# State summarisers
# ---------------------------------------------------------------------------


def summarize_state_for_trace(state: AgentState) -> dict[str, Any]:
    """Return a compact dict of key state fields — safe for JSONL output."""
    ticket = state.ticket_fields or {}
    filled = {k for k in _REQUIRED_TICKET_FIELDS if ticket.get(k)}
    missing = _REQUIRED_TICKET_FIELDS - filled

    return {
        "turn_id": state.turn_id,
        "message_count": len(state.messages),
        "active_ticket_fields": list(ticket.keys()),
        "missing_required_fields": sorted(missing),
        "ticket_complete": not missing and bool(ticket),
        "citations_count": len(state.citations),
        "has_audio": state.audio_path is not None,
    }


def summarize_state_change(
    before: dict[str, Any], after: dict[str, Any]
) -> dict[str, Any]:
    """Highlight what changed between two state snapshots."""
    changes: dict[str, Any] = {}

    # Ticket fields added / removed
    fields_before = set(before.get("active_ticket_fields", []))
    fields_after = set(after.get("active_ticket_fields", []))
    if fields_before != fields_after:
        changes["ticket_fields_added"] = sorted(fields_after - fields_before)
        changes["ticket_fields_removed"] = sorted(fields_before - fields_after)

    # Missing fields resolved
    missing_before = set(before.get("missing_required_fields", []))
    missing_after = set(after.get("missing_required_fields", []))
    resolved = missing_before - missing_after
    if resolved:
        changes["required_fields_resolved"] = sorted(resolved)

    # Ticket completed
    if not before.get("ticket_complete") and after.get("ticket_complete"):
        changes["ticket_became_complete"] = True

    # Citations appeared
    if after.get("citations_count", 0) > before.get("citations_count", 0):
        changes["citations_added"] = after["citations_count"] - before.get("citations_count", 0)

    # Audio generated
    if not before.get("has_audio") and after.get("has_audio"):
        changes["audio_generated"] = True

    return changes


# ---------------------------------------------------------------------------
# Decision summary (derived from tool choice — not raw CoT)
# ---------------------------------------------------------------------------


def derive_decision_summary(tool_name: str | None, tool_args: dict[str, Any] | None) -> str:
    """Return a short human-readable description of what the agent decided."""
    if tool_name is None:
        return "Generated final response — no further tool calls needed"

    args = tool_args or {}

    match tool_name:
        case "search_knowledge":
            q = str(args.get("query", ""))[:50]
            return f"Searching knowledge base: '{q}'"

        case "get_active_ticket_state":
            return "Checking current leave ticket state"

        case "update_ticket_state":
            keys = _extract_field_keys(args.get("fields_json", "{}"))
            if keys:
                return f"Saving collected fields: {', '.join(keys)}"
            return "Updating leave ticket state"

        case "clear_ticket_state":
            return "Cancelling and clearing the leave ticket"

        case "create_leave_ticket":
            lt = args.get("leave_type", "leave")
            return f"Submitting {lt} ticket (user confirmed)"

        case "generate_speech":
            return "Generating speech audio for the response"

        case "save_conversation_log":
            return "Saving conversation turn to log"

        case _:
            return f"Calling tool: {tool_name}"


def derive_tool_reason(
    tool_name: str,
    tool_args: dict[str, Any],
    state: AgentState,
) -> str:
    """Return a brief explanation of WHY this tool was selected."""
    args = tool_args or {}
    ticket = state.ticket_fields or {}
    filled = {k for k in _REQUIRED_TICKET_FIELDS if ticket.get(k)}
    missing = _REQUIRED_TICKET_FIELDS - filled

    match tool_name:
        case "search_knowledge":
            q = str(args.get("query", ""))[:60]
            return f"User asked a policy question; retrieving: '{q}'"

        case "get_active_ticket_state":
            if not ticket:
                return "Starting leave ticket flow; checking for any existing data"
            return "Need to know current ticket state before deciding next question"

        case "update_ticket_state":
            keys = _extract_field_keys(args.get("fields_json", "{}"))
            if keys:
                return f"User provided information for: {', '.join(keys)}"
            return "Persisting new leave ticket information from user"

        case "clear_ticket_state":
            return "User requested cancellation of the leave request"

        case "create_leave_ticket":
            return (
                "All required fields collected and user confirmed — submitting now"
                if not missing
                else "Submitting ticket as requested by user"
            )

        case "generate_speech":
            return "Converting final text response to audio output"

        case "save_conversation_log":
            return "Logging this turn for audit and demo evidence"

        case _:
            return f"Executing {tool_name} as needed"


# ---------------------------------------------------------------------------
# Tool result summariser
# ---------------------------------------------------------------------------


def summarize_tool_result(tool_name: str, result: str) -> str:
    """Return a short, readable summary of a tool's output."""
    r = str(result).strip()

    match tool_name:
        case "search_knowledge":
            chunks = r.count("[Source:")
            if chunks == 0:
                return "No matching knowledge chunks found"
            return f"Retrieved {chunks} knowledge chunk{'s' if chunks != 1 else ''}"

        case "get_active_ticket_state":
            if "No leave ticket" in r:
                return "No ticket in progress"
            try:
                data = json.loads(r)
                keys = list(data.keys())
                return f"Ticket has {len(keys)} field(s): {', '.join(keys)}"
            except json.JSONDecodeError:
                return r[:_MAX_RESULT_LEN]

        case "update_ticket_state":
            if r.startswith("Error"):
                return r[:_MAX_RESULT_LEN]
            keys = _extract_field_keys_from_update_result(r)
            if keys:
                return f"Updated {len(keys)} field(s): {', '.join(keys)}"
            return "Ticket state updated"

        case "clear_ticket_state":
            return "Ticket cleared"

        case "create_leave_ticket":
            if "successfully" in r:
                for line in r.splitlines():
                    if "Ticket ID:" in line:
                        return f"Ticket created — {line.strip()}"
                return "Ticket created successfully"
            return r[:_MAX_RESULT_LEN]

        case "generate_speech":
            if "Audio saved" in r:
                return "Audio file generated"
            return r[:_MAX_RESULT_LEN]

        case "save_conversation_log":
            return "Turn logged to JSONL"

        case _:
            return r[:_MAX_RESULT_LEN] if len(r) > _MAX_RESULT_LEN else r


# ---------------------------------------------------------------------------
# Tool args sanitiser (for trace storage)
# ---------------------------------------------------------------------------


def sanitize_tool_args(tool_args: dict[str, Any]) -> dict[str, Any]:
    """Truncate long values so they are safe and readable in trace output."""
    out: dict[str, Any] = {}
    for key, val in tool_args.items():
        if isinstance(val, str) and len(val) > _MAX_VALUE_LEN:
            out[key] = val[:_MAX_VALUE_LEN] + "…"
        else:
            out[key] = val
    return out


# ---------------------------------------------------------------------------
# Verbose console printer
# ---------------------------------------------------------------------------

_DIVIDER = "─" * 56


def print_verbose_trace(trace: Any, file: Any = None) -> None:  # noqa: ANN401
    """Print a demo-friendly step trace to the console.

    Args:
        trace: An AgentRunTrace instance.
        file: Output stream (defaults to stdout).
    """
    import sys

    out = file or sys.stdout

    def p(line: str = "") -> None:
        print(line, file=out)

    p()
    p(_DIVIDER)
    p(f" AGENT TRACE — Turn {trace.turn_id}")
    p(_DIVIDER)

    if not trace.steps:
        p("  (no steps recorded)")
        p(_DIVIDER)
        return

    for step in trace.steps:
        if step.is_final:
            p(f"  Step {step.step_index} → [final response]")
            p(f"  Decision: {step.decision_summary}")
            if step.assistant_message_preview:
                preview = step.assistant_message_preview[:100]
                p(f"  Preview:  \"{preview}{'…' if len(step.assistant_message_preview) > 100 else ''}\"")
        else:
            p(f"  Step {step.step_index} → {step.selected_tool}")
            p(f"  Decision: {step.decision_summary}")
            if step.selected_tool_reason:
                p(f"  Reason:   {step.selected_tool_reason}")
            if step.tool_args:
                for k, v in step.tool_args.items():
                    p(f"  Args:     {k} = {v!r}")
            if step.tool_result_summary:
                p(f"  Result:   {step.tool_result_summary}")

            # Show state changes if any
            changes = summarize_state_change(
                step.state_summary_before, step.state_summary_after
            )
            if changes:
                change_parts = []
                if changes.get("ticket_fields_added"):
                    change_parts.append(f"+fields: {changes['ticket_fields_added']}")
                if changes.get("required_fields_resolved"):
                    change_parts.append(f"resolved: {changes['required_fields_resolved']}")
                if changes.get("ticket_became_complete"):
                    change_parts.append("ticket COMPLETE")
                if changes.get("citations_added"):
                    change_parts.append(f"+{changes['citations_added']} citation(s)")
                if change_parts:
                    p(f"  Change:   {'; '.join(change_parts)}")

        p()

    summary_parts = []
    if trace.citations:
        summary_parts.append(f"{len(trace.citations)} citation(s)")
    if trace.audio_path:
        summary_parts.append("audio generated")
    if summary_parts:
        p(f"  Turn summary: {', '.join(summary_parts)}")
    p(_DIVIDER)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _extract_field_keys(fields_json: str) -> list[str]:
    """Parse a JSON string and return its top-level keys."""
    try:
        data = json.loads(fields_json)
        if isinstance(data, dict):
            return list(data.keys())
    except (json.JSONDecodeError, TypeError):
        pass
    return []


def _extract_field_keys_from_update_result(result_text: str) -> list[str]:
    """Try to extract field names from the update_ticket_state tool result."""
    # The result is "Ticket updated. Current fields:\n{...}"
    for line in result_text.splitlines():
        if line.strip().startswith("{"):
            try:
                data = json.loads("\n".join(result_text.split("\n")[1:]))
                return list(data.keys())
            except (json.JSONDecodeError, IndexError):
                break
    return []
