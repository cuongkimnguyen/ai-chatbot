"""Agent state for the ReAct loop."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class AgentState:
    """Mutable state carried across turns of the ReAct agent."""

    session_id: str
    turn_id: int = 0

    # Full conversation history as OpenAI-format messages (role/content dicts).
    messages: list[dict[str, Any]] = field(default_factory=list)

    # Leave ticket fields collected so far.
    ticket_fields: dict[str, Any] = field(default_factory=dict)

    # Latest assistant response text.
    last_answer: str = ""

    # Audio file path if TTS was generated.
    audio_path: str | None = None

    # Citations from the last knowledge search.
    citations: list[str] = field(default_factory=list)

    # ------------------------------------------------------------------ #
    # Security: backend-owned params — never derived from LLM-generated  #
    # tool arguments for write operations.                                 #
    # ------------------------------------------------------------------ #

    # Employee ID from the authenticated session. Overrides any employee_id
    # that the LLM might generate in tool arguments.
    authenticated_employee_id: str = ""

    # Staging area for the next write action. Populated after the "preview"
    # step (create_wfh_request, approve_request, etc.) so the "confirm" step
    # can read validated params from here instead of trusting LLM args.
    pending_action: dict[str, Any] = field(default_factory=dict)
