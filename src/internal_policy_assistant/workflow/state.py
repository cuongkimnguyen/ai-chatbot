"""LangGraph state definitions.

Two representations are maintained:
- ``ChatGraphState`` — Python dataclass, used by the CLI and in tests.
- ``LangGraphState`` — TypedDict, consumed by LangGraph ``StateGraph`` nodes.

The helper functions ``_to_chat_state`` and ``_from_chat_state`` in ``graph.py``
convert between them so the rest of the codebase can use whichever is convenient.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, TypedDict

from internal_policy_assistant.domain.models import RetrievedChunk


@dataclass(slots=True)
class ConversationTurn:
    role: str
    content: str


@dataclass(slots=True)
class ChatGraphState:
    # --- session -------------------------------------------------------
    session_id: str
    turn_id: int
    user_query: str

    # --- RAG -----------------------------------------------------------
    history: list[ConversationTurn] = field(default_factory=list)
    retrieved_chunks: list[RetrievedChunk] = field(default_factory=list)
    citations: list[str] = field(default_factory=list)
    answer_text: str = ""
    audio_path: str | None = None
    should_retrieve: bool = True
    errors: list[str] = field(default_factory=list)

    # --- routing -------------------------------------------------------
    intent: str = ""  # knowledge_question | leave_ticket_request | smalltalk_or_other | confirm

    # --- leave ticket slot filling ------------------------------------
    ticket_fields: dict[str, Any] = field(default_factory=dict)
    missing_fields: list[str] = field(default_factory=list)
    awaiting_confirmation: bool = False
    submission_result: dict[str, Any] | None = None


class LangGraphState(TypedDict):
    """TypedDict state consumed by LangGraph ``StateGraph`` nodes.

    Nodes return partial dicts that LangGraph merges into the running state.
    All list/dict fields default to empty; string fields to ""; booleans to False.
    """

    # --- session -------------------------------------------------------
    session_id: str
    turn_id: int
    user_query: str

    # --- RAG -----------------------------------------------------------
    # [{"role": "user"|"assistant", "content": "..."}]
    history: list[dict[str, str]]
    # serialised RetrievedChunk: {"chunk_id", "text", "metadata", "score"}
    retrieved_chunks: list[dict]
    citations: list[str]
    answer_text: str
    audio_path: str | None
    should_retrieve: bool
    errors: list[str]

    # --- routing -------------------------------------------------------
    intent: str

    # --- leave ticket slot filling ------------------------------------
    ticket_fields: dict[str, Any]
    missing_fields: list[str]
    awaiting_confirmation: bool
    submission_result: dict[str, Any] | None
