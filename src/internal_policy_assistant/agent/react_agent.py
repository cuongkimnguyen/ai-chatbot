"""ReAct agent loop with structured step tracing (async).

Implements the Reason + Act pattern using the OpenAI chat completions API with
tool/function calling.  Every iteration records a typed AgentStepTrace so the
full decision flow is observable without leaking raw chain-of-thought.

Design:
- The LLM calls tools natively via OpenAI function calling.
- MCP tools are routed through McpRegistry (async).
- Local session-stateful tools (ticket state) run in-process.
- Decision summaries are DERIVED from tool names/args (deterministic).
- No extra LLM call is needed to produce observability data.
- The loop continues until the model responds without tool calls.

Security — param ownership model:
  LLM-owned params: query strings, filter values, extracted ticket fields.
    The LLM reasons over conversation context to produce these safely.
  Backend-resolved params: employee_id (always from authenticated session),
    pending write-action fields (always from state.pending_action, not LLM args).
    This prevents prompt injection from controlling who a request is filed for
    or which approval is acted upon.

  BACKEND_RESOLVED_TOOLS have their schemas stripped of required params before
  being shown to the LLM — the LLM selects the tool (intent routing), the
  backend injects the authoritative params from AgentState.
"""

from __future__ import annotations

import datetime
import json
import logging
from typing import TYPE_CHECKING, Any, Callable

if TYPE_CHECKING:
    from openai import OpenAI
else:
    OpenAI = Any

from .agent_constants import BACKEND_RESOLVED_TOOLS
from .agent_state import AgentState
from .mcp_registry import McpRegistry
from .system_prompt import SYSTEM_PROMPT
from .tool_registry import TicketContext
from .trace_helpers import (
    derive_decision_summary,
    derive_tool_reason,
    sanitize_tool_args,
    summarize_state_for_trace,
    summarize_tool_result,
)
from .trace_models import AgentRunTrace, AgentStepTrace

logger = logging.getLogger(__name__)

MAX_ITERATIONS = 10

# ---------------------------------------------------------------------------
# Param resolver registry (factory pattern)
# ---------------------------------------------------------------------------

# Each resolver is a pure function: (state, ticket_ctx) → args dict.
# Named functions (not lambdas) so tracebacks are readable and each resolver
# can be imported and unit-tested independently.
ParamResolver = Callable[["AgentState", "TicketContext | None"], dict[str, Any]]


# ── Employee self-service ─────────────────────────────────────────────────

def _resolve_leave_balance(state: AgentState, _ctx: Any) -> dict[str, Any]:
    return {"employee_id": state.authenticated_employee_id}


def _resolve_wfh_quota(state: AgentState, _ctx: Any) -> dict[str, Any]:
    return {"employee_id": state.authenticated_employee_id}


def _resolve_notifications(state: AgentState, _ctx: Any) -> dict[str, Any]:
    return {"employee_id": state.authenticated_employee_id}


def _resolve_pending_approvals(state: AgentState, _ctx: Any) -> dict[str, Any]:
    return {"approver_id": state.authenticated_employee_id}


# ── WFH request flow ──────────────────────────────────────────────────────

def _resolve_wfh_request(state: AgentState, _ctx: Any) -> dict[str, Any]:
    p = state.pending_action
    return {
        "employee_id": state.authenticated_employee_id,
        "date": p.get("date", ""),
        "reason": p.get("reason", ""),
        "contact_availability": p.get("contact_availability", ""),
    }


# ── Leave ticket flow ─────────────────────────────────────────────────────

def _resolve_create_leave_ticket(state: AgentState, ctx: Any) -> dict[str, Any]:
    fields = dict(ctx.fields) if ctx is not None else {}
    fields["employee_id"] = state.authenticated_employee_id  # always authoritative
    return fields


# ── General ticket flow ───────────────────────────────────────────────────

def _resolve_ticket(state: AgentState, _ctx: Any) -> dict[str, Any]:
    p = state.pending_action
    return {
        "employee_id": state.authenticated_employee_id,
        "ticket_type": p.get("ticket_type", ""),
        "subject": p.get("subject", ""),
        "description": p.get("description", ""),
    }


# ── Approval flow ─────────────────────────────────────────────────────────

def _resolve_approve(state: AgentState, _ctx: Any) -> dict[str, Any]:
    return {"approval_id": state.pending_action.get("approval_id", "")}


def _resolve_reject(state: AgentState, _ctx: Any) -> dict[str, Any]:
    return {
        "approval_id": state.pending_action.get("approval_id", ""),
        "reason": state.pending_action.get("reason", ""),
    }


# ── Notification flow ─────────────────────────────────────────────────────

def _resolve_reminder(state: AgentState, _ctx: Any) -> dict[str, Any]:
    p = state.pending_action
    return {
        "employee_id": p.get("target_employee_id", state.authenticated_employee_id),
        "message": p.get("message", ""),
    }


# Registry: tool name → resolver function.
# Adding a new backend-resolved tool = one new entry here + one in BACKEND_RESOLVED_TOOLS.
_PARAM_RESOLVERS: dict[str, ParamResolver] = {
    # Employee self-service
    "check_leave_balance":   _resolve_leave_balance,
    "check_wfh_quota":       _resolve_wfh_quota,
    "check_notifications":   _resolve_notifications,
    "get_pending_approvals": _resolve_pending_approvals,
    # WFH request flow
    "create_wfh_request":    _resolve_wfh_request,
    "submit_wfh_request":    _resolve_wfh_request,
    # Leave ticket flow
    "create_leave_ticket":   _resolve_create_leave_ticket,
    # General ticket flow
    "create_ticket":         _resolve_ticket,
    "submit_ticket":         _resolve_ticket,
    # Approval flow
    "approve_request":       _resolve_approve,
    "confirm_approve":       _resolve_approve,
    "reject_request":        _resolve_reject,
    "confirm_reject":        _resolve_reject,
    # Notification flow
    "send_reminder":         _resolve_reminder,
    "confirm_send_reminder": _resolve_reminder,
}


# ---------------------------------------------------------------------------
# Local tool schema helpers
# ---------------------------------------------------------------------------


def _local_tool_to_openai_schema(tool: Any) -> dict[str, Any]:
    """Convert a local langchain Tool to an OpenAI function-calling schema."""
    if tool.name in BACKEND_RESOLVED_TOOLS:
        parameters: dict[str, Any] = {"type": "object", "properties": {}}
    elif hasattr(tool, "args_schema") and tool.args_schema is not None:
        parameters = tool.args_schema.model_json_schema()
        parameters.pop("$schema", None)
        parameters.pop("title", None)
    else:
        parameters = {"type": "object", "properties": {}}

    return {
        "type": "function",
        "function": {
            "name": tool.name,
            "description": tool.description or "",
            "parameters": parameters,
        },
    }


# ---------------------------------------------------------------------------
# Agent
# ---------------------------------------------------------------------------


class ReactAgent:
    """Reason + Act agent backed by OpenAI function calling (async).

    Tools are split into two sources:
    - MCP tools: discovered at startup via McpRegistry (remote servers).
    - Local tools: session-stateful ticket tools running in-process.

    Every call to ``run_turn`` returns an ``AgentRunTrace`` alongside the
    answer and updated state, enabling full step-level observability.

    Usage::

        agent = ReactAgent(client, model, mcp_registry, local_tools, ticket_ctx)
        answer, state, trace = await agent.run_turn("What is the leave policy?", state)
    """

    def __init__(
        self,
        client: OpenAI,
        model: str,
        mcp_registry: McpRegistry,
        local_tools: list[Any],
        ticket_ctx: TicketContext | None = None,
    ) -> None:
        self.client = client
        self.model = model
        self._mcp_registry = mcp_registry
        self._ticket_ctx = ticket_ctx

        # Local tools dict for quick lookup by name
        self._local_tools: dict[str, Any] = {t.name: t for t in local_tools}

        # Combined tool schemas: MCP schemas + local tool schemas
        mcp_schemas = mcp_registry.get_openai_schemas()
        local_schemas = [_local_tool_to_openai_schema(t) for t in local_tools]
        self._tool_schemas: list[dict[str, Any]] = mcp_schemas + local_schemas

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def run_turn(
        self, user_message: str, state: AgentState
    ) -> tuple[str, AgentState, AgentRunTrace]:
        """Process one user message.

        Args:
            user_message: Raw text from the user.
            state: Current AgentState (mutated in-place and returned).

        Returns:
            ``(answer_text, updated_state, trace)``
        """
        state.turn_id += 1
        state.messages.append({"role": "user", "content": user_message})

        trace = AgentRunTrace(
            session_id=state.session_id,
            turn_id=state.turn_id,
            user_message=user_message,
            timestamp=_now(),
        )

        msgs: list[dict[str, Any]] = [
            {"role": "system", "content": SYSTEM_PROMPT}
        ] + list(state.messages)

        try:
            answer = await self._react_loop(msgs, state, trace)
        except Exception as exc:
            logger.exception("ReAct loop failed")
            trace.error = str(exc)
            answer = "I encountered an error processing your request. Please try again."

        state.messages.append({"role": "assistant", "content": answer})
        state.last_answer = answer

        trace.final_response = answer
        trace.final_response_preview = answer[:200]
        trace.citations = list(state.citations)
        trace.audio_path = state.audio_path

        return answer, state, trace

    # ------------------------------------------------------------------
    # Internal: ReAct loop
    # ------------------------------------------------------------------

    async def _react_loop(
        self,
        msgs: list[dict[str, Any]],
        state: AgentState,
        trace: AgentRunTrace,
    ) -> str:
        """Reason → Act → Observe loop with per-step trace recording."""
        step_index = 0

        for _ in range(MAX_ITERATIONS):
            state_before = summarize_state_for_trace(state)

            response = await self.client.chat.completions.create(
                model=self.model,
                messages=msgs,  # type: ignore[arg-type]
                tools=self._tool_schemas if self._tool_schemas else None,
                tool_choice="auto" if self._tool_schemas else None,
            )

            msg = response.choices[0].message

            # Serialize assistant message back into running history.
            assistant_msg: dict[str, Any] = {
                "role": "assistant",
                "content": msg.content,
            }
            if msg.tool_calls:
                assistant_msg["tool_calls"] = [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {
                            "name": tc.function.name,
                            "arguments": tc.function.arguments,
                        },
                    }
                    for tc in msg.tool_calls
                ]
            msgs.append(assistant_msg)

            # ── Terminal condition: no tool calls → final answer ──────────
            if not msg.tool_calls:
                step_index += 1
                answer_text = msg.content or ""
                trace.add_step(
                    AgentStepTrace(
                        step_index=step_index,
                        decision_summary=derive_decision_summary(None, None),
                        selected_tool=None,
                        selected_tool_reason=None,
                        tool_args=None,
                        tool_result_summary=None,
                        state_summary_before=state_before,
                        state_summary_after=summarize_state_for_trace(state),
                        is_final=True,
                        assistant_message_preview=answer_text[:120],
                        timestamp=_now(),
                    )
                )
                return answer_text

            # ── Execute each tool call ────────────────────────────────────
            for tool_call in msg.tool_calls:
                step_index += 1
                tool_name = tool_call.function.name
                try:
                    raw_args = tool_call.function.arguments or "{}"
                    tool_args: dict[str, Any] = json.loads(raw_args)
                except json.JSONDecodeError:
                    tool_args = {}

                logger.info("Tool call: %s %s", tool_name, tool_args)

                # I4: refresh state_before for each individual tool call in a batch
                state_before = summarize_state_for_trace(state)

                tool_result = await self._execute_tool(
                    name=tool_name,
                    args=tool_args,
                    tool_call_id=tool_call.id,
                    state=state,
                )

                state_after = summarize_state_for_trace(state)
                result_summary = summarize_tool_result(tool_name, tool_result)
                decision = derive_decision_summary(tool_name, tool_args)
                reason = derive_tool_reason(tool_name, tool_args, state)

                trace.add_step(
                    AgentStepTrace(
                        step_index=step_index,
                        decision_summary=decision,
                        selected_tool=tool_name,
                        selected_tool_reason=reason,
                        tool_args=sanitize_tool_args(tool_args),
                        tool_result_summary=result_summary,
                        state_summary_before=state_before,
                        state_summary_after=state_after,
                        is_final=False,
                        assistant_message_preview=None,
                        timestamp=_now(),
                    )
                )

                msgs.append(
                    {
                        "role": "tool",
                        "tool_call_id": tool_call.id,
                        "content": tool_result,
                    }
                )

        # Guard: hit iteration limit — force a plain response.
        logger.warning("ReAct loop hit MAX_ITERATIONS (%d)", MAX_ITERATIONS)
        fallback = await self.client.chat.completions.create(
            model=self.model,
            messages=msgs,  # type: ignore[arg-type]
        )
        return fallback.choices[0].message.content or ""

    # ------------------------------------------------------------------
    # Internal: param resolver
    # ------------------------------------------------------------------

    def _resolve_params(
        self,
        tool_name: str,
        llm_args: dict[str, Any],
        state: AgentState,
    ) -> dict[str, Any]:
        """Return the authoritative params for a tool call.

        LLM-owned tools: llm_args passed through unchanged.
        Backend-resolved tools: resolver from _PARAM_RESOLVERS called with
          validated AgentState — LLM-generated args discarded entirely.
        """
        if tool_name not in BACKEND_RESOLVED_TOOLS:
            return llm_args
        resolver = _PARAM_RESOLVERS.get(tool_name)
        if resolver is None:
            logger.warning("No resolver registered for backend-resolved tool %r", tool_name)
            return {}
        return resolver(state, self._ticket_ctx)

    # ------------------------------------------------------------------
    # Internal: tool execution
    # ------------------------------------------------------------------

    async def _execute_tool(
        self,
        name: str,
        args: dict[str, Any],
        tool_call_id: str,
        state: AgentState,
    ) -> str:
        """Invoke a tool and return its string result.

        Routes to local in-process tools first; falls back to MCP registry.
        Args are pre-parsed by the caller (no double json.loads).
        """
        llm_args = args

        # Security: for write/sensitive tools, resolve params from validated
        # AgentState instead of using LLM-generated arguments.
        args = self._resolve_params(name, llm_args, state)
        if name in BACKEND_RESOLVED_TOOLS:
            logger.info("Params for %r resolved from backend state (LLM args discarded)", name)

        # ── Local tools (in-process) ──────────────────────────────────────
        if name in self._local_tools:
            try:
                result = self._local_tools[name].invoke(args)
            except Exception as exc:
                logger.exception("Local tool %r raised an error", name)
                return f"Tool error ({name}): {exc}"
        else:
            # ── MCP tools (remote) ────────────────────────────────────────
            result = await self._mcp_registry.call_tool(name, args)

        result_str = str(result)

        # Update state.citations when a knowledge search ran.
        if name == "search_knowledge":
            citations = [
                line.replace("[Source: ", "").rstrip("]")
                for line in result_str.splitlines()
                if line.startswith("[Source:")
            ]
            if citations:
                state.citations = citations

        # Sync ticket context → agent state so trace helpers see current fields.
        if self._ticket_ctx is not None and name in {
            "update_ticket_state",
            "clear_ticket_state",
            "create_leave_ticket",
        }:
            state.ticket_fields = dict(self._ticket_ctx.fields)

        return result_str


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()
