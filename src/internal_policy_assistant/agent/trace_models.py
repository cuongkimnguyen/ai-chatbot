"""Typed models for the agent step trace / observability layer.

These models capture every decision and action the ReAct agent makes so a
live demo can show the full Reason → Act → Observe cycle in a readable way.

Key design choices:
- Decision summaries are DERIVED from tool calls (deterministic, not raw CoT).
- No internal LLM chain-of-thought is stored or exposed.
- All fields are concise and presentation-friendly.
- Records are serialisable to JSONL for post-session inspection.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class AgentStepTrace:
    """One iteration of the Reason + Act loop.

    A single turn may contain multiple steps — one per tool call — followed by
    one final step that carries the assistant's text response.
    """

    step_index: int
    """1-based counter within the current turn."""

    decision_summary: str
    """Short, human-readable description of what the agent decided to do."""

    selected_tool: str | None
    """Tool the agent called, or None when producing the final response."""

    selected_tool_reason: str | None
    """Brief explanation of why this tool was selected (derived, not raw CoT)."""

    tool_args: dict[str, Any] | None
    """Arguments passed to the tool (sanitised — long values truncated)."""

    tool_result_summary: str | None
    """Concise summary of what the tool returned."""

    state_summary_before: dict[str, Any]
    """Snapshot of key state fields BEFORE this step."""

    state_summary_after: dict[str, Any]
    """Snapshot of key state fields AFTER this step."""

    is_final: bool
    """True when this step produced the agent's final text response."""

    assistant_message_preview: str | None
    """First 120 chars of the assistant's text (only set on the final step)."""

    timestamp: str
    """ISO timestamp when this step was recorded."""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class AgentRunTrace:
    """Full trace for one conversational turn (one user message → one reply).

    Contains all step traces plus turn-level metadata.
    """

    session_id: str
    turn_id: int
    user_message: str

    steps: list[AgentStepTrace] = field(default_factory=list)

    final_response: str = ""
    final_response_preview: str = ""
    """First 200 chars of the final response for quick inspection."""

    citations: list[str] = field(default_factory=list)
    audio_path: str | None = None
    error: str | None = None

    total_steps: int = 0
    total_tool_calls: int = 0

    timestamp: str = ""

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["steps"] = [s.to_dict() for s in self.steps]
        return d

    # ------------------------------------------------------------------
    # Convenience
    # ------------------------------------------------------------------

    def tool_names(self) -> list[str]:
        """Return the ordered list of tools called during this turn."""
        return [s.selected_tool for s in self.steps if s.selected_tool is not None]

    def add_step(self, step: AgentStepTrace) -> None:
        self.steps.append(step)
        self.total_steps = len(self.steps)
        self.total_tool_calls = sum(1 for s in self.steps if s.selected_tool is not None)
