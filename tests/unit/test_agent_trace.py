"""Unit tests for the ReAct agent step trace / observability layer.

These tests verify that:
- AgentStepTrace and AgentRunTrace models are created correctly.
- Decision summaries are derived correctly from tool names/args.
- State summaries capture the right fields.
- Tool result summaries are concise and readable.
- Verbose console output is generated without errors.
- The full agent produces a trace when run against a mocked OpenAI client.
- No raw chain-of-thought (full LLM output) is stored in trace fields.
"""

from __future__ import annotations

import io
import json
from dataclasses import asdict
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch
import pytest

import pytest

from internal_policy_assistant.agent.agent_state import AgentState
from internal_policy_assistant.agent.trace_helpers import (
    derive_decision_summary,
    derive_tool_reason,
    print_verbose_trace,
    sanitize_tool_args,
    summarize_state_for_trace,
    summarize_state_change,
    summarize_tool_result,
)
from internal_policy_assistant.agent.trace_models import AgentRunTrace, AgentStepTrace


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


def _make_state(**kwargs: Any) -> AgentState:
    defaults = dict(session_id="sess-test", turn_id=1)
    defaults.update(kwargs)
    return AgentState(**defaults)


def _make_step(
    step_index: int = 1,
    tool: str | None = "search_knowledge",
    is_final: bool = False,
    **kwargs: Any,
) -> AgentStepTrace:
    return AgentStepTrace(
        step_index=step_index,
        decision_summary=derive_decision_summary(tool, kwargs.get("tool_args")),
        selected_tool=tool,
        selected_tool_reason="test reason",
        tool_args=kwargs.get("tool_args"),
        tool_result_summary="test result",
        state_summary_before={},
        state_summary_after={},
        is_final=is_final,
        assistant_message_preview=kwargs.get("assistant_message_preview"),
        timestamp="2026-04-18T00:00:00+00:00",
    )


# ---------------------------------------------------------------------------
# AgentStepTrace / AgentRunTrace model tests
# ---------------------------------------------------------------------------


class TestTraceModels:
    def test_step_trace_created(self):
        step = _make_step()
        assert step.step_index == 1
        assert step.selected_tool == "search_knowledge"
        assert step.is_final is False
        assert step.timestamp

    def test_run_trace_created(self):
        trace = AgentRunTrace(
            session_id="s1",
            turn_id=1,
            user_message="hello",
            timestamp="2026-04-18T00:00:00+00:00",
        )
        assert trace.total_steps == 0
        assert trace.total_tool_calls == 0
        assert trace.steps == []

    def test_add_step_updates_counts(self):
        trace = AgentRunTrace(
            session_id="s1", turn_id=1, user_message="q", timestamp="t"
        )
        trace.add_step(_make_step(1, "search_knowledge"))
        trace.add_step(_make_step(2, "get_active_ticket_state"))
        trace.add_step(_make_step(3, None, is_final=True))

        assert trace.total_steps == 3
        assert trace.total_tool_calls == 2

    def test_tool_names_list(self):
        trace = AgentRunTrace(
            session_id="s1", turn_id=1, user_message="q", timestamp="t"
        )
        trace.add_step(_make_step(1, "search_knowledge"))
        trace.add_step(_make_step(2, "update_ticket_state"))
        trace.add_step(_make_step(3, None, is_final=True))

        assert trace.tool_names() == ["search_knowledge", "update_ticket_state"]

    def test_to_dict_is_serialisable(self):
        trace = AgentRunTrace(
            session_id="s1", turn_id=1, user_message="q", timestamp="t"
        )
        trace.add_step(_make_step(1, "search_knowledge", tool_args={"query": "leave"}))
        d = trace.to_dict()
        assert json.dumps(d)  # must not raise


# ---------------------------------------------------------------------------
# Decision summary tests
# ---------------------------------------------------------------------------


class TestDecisionSummary:
    def test_final_summary(self):
        s = derive_decision_summary(None, None)
        assert "final" in s.lower()
        assert "tool" in s.lower()

    def test_search_knowledge_summary_includes_query(self):
        s = derive_decision_summary("search_knowledge", {"query": "annual leave"})
        assert "annual leave" in s

    def test_update_ticket_state_summary_shows_keys(self):
        s = derive_decision_summary(
            "update_ticket_state",
            {"fields_json": '{"leave_type": "annual", "start_date": "2026-04-20"}'},
        )
        assert "leave_type" in s or "start_date" in s

    def test_create_leave_ticket_summary(self):
        s = derive_decision_summary(
            "create_leave_ticket",
            {"employee_id": "EMP-001", "leave_type": "sick"},
        )
        assert "ticket" in s.lower() or "sick" in s.lower()

    def test_clear_ticket_summary(self):
        s = derive_decision_summary("clear_ticket_state", {})
        assert "cancel" in s.lower() or "clear" in s.lower()

    def test_unknown_tool_summary(self):
        s = derive_decision_summary("some_new_tool", {"foo": "bar"})
        assert "some_new_tool" in s


# ---------------------------------------------------------------------------
# Tool reason tests
# ---------------------------------------------------------------------------


class TestToolReason:
    def test_search_knowledge_reason_includes_query(self):
        state = _make_state()
        r = derive_tool_reason("search_knowledge", {"query": "sick leave"}, state)
        assert "sick leave" in r

    def test_update_ticket_reason_shows_keys(self):
        state = _make_state()
        r = derive_tool_reason(
            "update_ticket_state",
            {"fields_json": '{"leave_type": "annual"}'},
            state,
        )
        assert "leave_type" in r

    def test_create_ticket_reason_when_all_fields_present(self):
        state = _make_state(
            ticket_fields={
                "employee_id": "E1",
                "leave_type": "annual",
                "start_date": "2026-04-20",
                "end_date": "2026-04-21",
                "reason": "vacation",
            }
        )
        r = derive_tool_reason("create_leave_ticket", {}, state)
        assert "confirm" in r.lower() or "collect" in r.lower() or "submit" in r.lower()


# ---------------------------------------------------------------------------
# State summary tests
# ---------------------------------------------------------------------------


class TestStateSummary:
    def test_empty_state_summary(self):
        state = _make_state()
        s = summarize_state_for_trace(state)
        assert s["turn_id"] == 1
        assert s["active_ticket_fields"] == []
        assert s["ticket_complete"] is False
        assert s["citations_count"] == 0

    def test_state_summary_with_ticket(self):
        state = _make_state(
            ticket_fields={
                "employee_id": "E1",
                "leave_type": "annual",
                "start_date": "2026-04-20",
                "end_date": "2026-04-21",
                "reason": "rest",
            }
        )
        s = summarize_state_for_trace(state)
        assert s["ticket_complete"] is True
        assert s["missing_required_fields"] == []

    def test_state_summary_partial_ticket(self):
        state = _make_state(ticket_fields={"leave_type": "annual"})
        s = summarize_state_for_trace(state)
        assert s["ticket_complete"] is False
        assert "reason" in s["missing_required_fields"]

    def test_state_change_detects_new_fields(self):
        before = {"active_ticket_fields": ["leave_type"], "missing_required_fields": ["start_date", "end_date", "reason", "employee_id"], "ticket_complete": False, "citations_count": 0, "has_audio": False, "turn_id": 1, "message_count": 1}
        after = {"active_ticket_fields": ["leave_type", "start_date"], "missing_required_fields": ["end_date", "reason", "employee_id"], "ticket_complete": False, "citations_count": 0, "has_audio": False, "turn_id": 1, "message_count": 2}
        change = summarize_state_change(before, after)
        assert "start_date" in change.get("ticket_fields_added", [])
        assert "start_date" in change.get("required_fields_resolved", [])


# ---------------------------------------------------------------------------
# Tool result summary tests
# ---------------------------------------------------------------------------


class TestToolResultSummary:
    def test_search_knowledge_counts_chunks(self):
        raw = "[Source: policy.md]\nSome text.\n\n---\n\n[Source: guide.md]\nMore text."
        s = summarize_tool_result("search_knowledge", raw)
        assert "2" in s

    def test_search_knowledge_no_results(self):
        s = summarize_tool_result("search_knowledge", "No relevant information found")
        assert "No" in s or "0" in s or "matching" in s

    def test_update_ticket_result_summary(self):
        raw = 'Ticket updated. Current fields:\n{"leave_type": "annual", "start_date": "2026-04-20"}'
        s = summarize_tool_result("update_ticket_state", raw)
        assert "updated" in s.lower() or "field" in s.lower()

    def test_create_ticket_result_summary(self):
        raw = "Leave ticket created successfully!\nTicket ID: LV-20260418-0001\nStatus: created\nSummary..."
        s = summarize_tool_result("create_leave_ticket", raw)
        assert "LV-20260418-0001" in s or "created" in s.lower()

    def test_clear_ticket_result_summary(self):
        s = summarize_tool_result("clear_ticket_state", "Leave ticket cleared.")
        assert "clear" in s.lower()

    def test_long_result_is_truncated(self):
        long_result = "x" * 500
        s = summarize_tool_result("unknown_tool", long_result)
        assert len(s) <= 210  # _MAX_RESULT_LEN + ellipsis


# ---------------------------------------------------------------------------
# Sanitise tool args
# ---------------------------------------------------------------------------


class TestSanitizeToolArgs:
    def test_short_values_unchanged(self):
        args = {"query": "short", "num": 3}
        result = sanitize_tool_args(args)
        assert result == args

    def test_long_string_truncated(self):
        args = {"text": "a" * 200}
        result = sanitize_tool_args(args)
        assert len(result["text"]) <= 85  # _MAX_VALUE_LEN + "…"
        assert result["text"].endswith("…")

    def test_non_string_values_unchanged(self):
        args = {"flag": True, "count": 42, "nested": {"a": 1}}
        result = sanitize_tool_args(args)
        assert result["flag"] is True
        assert result["count"] == 42


# ---------------------------------------------------------------------------
# Verbose console output
# ---------------------------------------------------------------------------


class TestVerboseOutput:
    def _make_trace(self) -> AgentRunTrace:
        trace = AgentRunTrace(
            session_id="s1",
            turn_id=2,
            user_message="How many leave days do I get?",
            final_response="You get 18 days.",
            timestamp="2026-04-18T00:00:00+00:00",
        )
        trace.add_step(
            AgentStepTrace(
                step_index=1,
                decision_summary="Searching knowledge base: 'annual leave'",
                selected_tool="search_knowledge",
                selected_tool_reason="User asked a policy question",
                tool_args={"query": "annual leave"},
                tool_result_summary="Retrieved 2 knowledge chunks",
                state_summary_before={"citations_count": 0, "active_ticket_fields": [], "missing_required_fields": [], "ticket_complete": False, "has_audio": False, "turn_id": 2, "message_count": 1},
                state_summary_after={"citations_count": 2, "active_ticket_fields": [], "missing_required_fields": [], "ticket_complete": False, "has_audio": False, "turn_id": 2, "message_count": 1},
                is_final=False,
                assistant_message_preview=None,
                timestamp="2026-04-18T00:00:00+00:00",
            )
        )
        trace.add_step(
            AgentStepTrace(
                step_index=2,
                decision_summary="Generated final response — no further tool calls needed",
                selected_tool=None,
                selected_tool_reason=None,
                tool_args=None,
                tool_result_summary=None,
                state_summary_before={"citations_count": 2, "active_ticket_fields": [], "missing_required_fields": [], "ticket_complete": False, "has_audio": False, "turn_id": 2, "message_count": 1},
                state_summary_after={"citations_count": 2, "active_ticket_fields": [], "missing_required_fields": [], "ticket_complete": False, "has_audio": False, "turn_id": 2, "message_count": 2},
                is_final=True,
                assistant_message_preview="You get 18 annual leave days per calendar year.",
                timestamp="2026-04-18T00:00:00+00:00",
            )
        )
        return trace

    def test_verbose_output_contains_tool_name(self):
        buf = io.StringIO()
        trace = self._make_trace()
        print_verbose_trace(trace, file=buf)
        output = buf.getvalue()
        assert "search_knowledge" in output

    def test_verbose_output_contains_turn_id(self):
        buf = io.StringIO()
        trace = self._make_trace()
        print_verbose_trace(trace, file=buf)
        output = buf.getvalue()
        assert "Turn 2" in output

    def test_verbose_output_contains_decision_summary(self):
        buf = io.StringIO()
        trace = self._make_trace()
        print_verbose_trace(trace, file=buf)
        output = buf.getvalue()
        assert "Searching knowledge base" in output

    def test_verbose_output_contains_result_summary(self):
        buf = io.StringIO()
        trace = self._make_trace()
        print_verbose_trace(trace, file=buf)
        output = buf.getvalue()
        assert "2 knowledge chunks" in output

    def test_verbose_output_marks_final_step(self):
        buf = io.StringIO()
        trace = self._make_trace()
        print_verbose_trace(trace, file=buf)
        output = buf.getvalue()
        assert "final response" in output.lower()

    def test_verbose_output_does_not_contain_raw_cot(self):
        """No raw chain-of-thought should appear — only our derived summaries."""
        buf = io.StringIO()
        trace = self._make_trace()
        print_verbose_trace(trace, file=buf)
        output = buf.getvalue()
        # Raw CoT indicators that should NOT appear
        for marker in ["<think>", "Let me reason", "I should first", "I will now"]:
            assert marker not in output, f"Found CoT marker: {marker!r}"

    def test_empty_trace_does_not_crash(self):
        buf = io.StringIO()
        trace = AgentRunTrace(
            session_id="s1", turn_id=1, user_message="hi", timestamp="t"
        )
        print_verbose_trace(trace, file=buf)  # should not raise
        assert "no steps" in buf.getvalue()


# ---------------------------------------------------------------------------
# ReactAgent integration test (mocked OpenAI)
# ---------------------------------------------------------------------------


class TestReactAgentTrace:
    """Integration tests that mock the OpenAI client to verify trace recording."""

    def _mock_client(self, tool_calls_sequence: list[list[dict] | None]) -> MagicMock:
        """Build a mock async OpenAI client that returns a pre-defined sequence of responses."""
        client = MagicMock()
        responses = []

        for tool_calls in tool_calls_sequence:
            choice = MagicMock()
            msg = MagicMock()
            msg.content = "Final answer." if tool_calls is None else None
            if tool_calls is None:
                msg.tool_calls = []
            else:
                tc_mocks = []
                for tc in tool_calls:
                    tc_mock = MagicMock()
                    tc_mock.id = f"call_{tc['name']}"
                    tc_mock.function.name = tc["name"]
                    tc_mock.function.arguments = json.dumps(tc.get("args", {}))
                    tc_mocks.append(tc_mock)
                msg.tool_calls = tc_mocks
            choice.message = msg
            resp = MagicMock()
            resp.choices = [choice]
            responses.append(resp)

        client.chat.completions.create = AsyncMock(side_effect=responses)
        return client

    def _make_agent(self, client: MagicMock, mcp_tool_result: str = "Policy text. [Source: policy.md]") -> Any:
        from internal_policy_assistant.agent.react_agent import ReactAgent
        from internal_policy_assistant.agent.tool_registry import TicketContext
        from internal_policy_assistant.agent.local_tools import create_local_tools
        from internal_policy_assistant.agent.mcp_registry import McpRegistry

        ctx = TicketContext()
        local_tools = create_local_tools(ctx)

        mock_registry = MagicMock(spec=McpRegistry)
        mock_registry.get_openai_schemas.return_value = [
            {"type": "function", "function": {"name": "search_knowledge", "description": "Search", "parameters": {"type": "object", "properties": {"query": {"type": "string"}}}}},
            {"type": "function", "function": {"name": "create_leave_ticket", "description": "Create ticket", "parameters": {"type": "object", "properties": {}}}},
        ]
        mock_registry.call_tool = AsyncMock(return_value=mcp_tool_result)

        agent = ReactAgent(client=client, model="test-model", mcp_registry=mock_registry, local_tools=local_tools, ticket_ctx=ctx)
        return agent, ctx

    @pytest.mark.asyncio
    async def test_trace_created_for_knowledge_question(self):
        """Knowledge Q&A: search_knowledge called then final response."""
        client = self._mock_client(
            [
                [{"name": "search_knowledge", "args": {"query": "leave policy"}}],
                None,  # final response
            ]
        )
        agent, _ = self._make_agent(client)
        state = AgentState(session_id="s1")

        _, _, trace = await agent.run_turn("What is the leave policy?", state)

        assert trace.turn_id == 1
        assert trace.total_tool_calls == 1
        assert "search_knowledge" in trace.tool_names()
        assert trace.final_response == "Final answer."

    @pytest.mark.asyncio
    async def test_trace_records_selected_tool(self):
        client = self._mock_client(
            [
                [{"name": "get_active_ticket_state", "args": {}}],
                None,
            ]
        )
        agent, _ = self._make_agent(client)
        state = AgentState(session_id="s1")

        _, _, trace = await agent.run_turn("I want to apply for leave", state)

        tool_step = next(s for s in trace.steps if s.selected_tool is not None)
        assert tool_step.selected_tool == "get_active_ticket_state"
        assert tool_step.selected_tool_reason is not None
        assert len(tool_step.selected_tool_reason) > 0

    @pytest.mark.asyncio
    async def test_trace_records_state_change(self):
        """update_ticket_state should trigger a state change in the trace."""
        client = self._mock_client(
            [
                [
                    {
                        "name": "update_ticket_state",
                        "args": {"fields_json": '{"leave_type": "annual"}'},
                    }
                ],
                None,
            ]
        )
        agent, _ = self._make_agent(client)
        state = AgentState(session_id="s1")

        _, _, trace = await agent.run_turn("I want annual leave", state)

        tool_step = next(s for s in trace.steps if s.selected_tool == "update_ticket_state")
        # State after should show the new field
        assert "leave_type" in tool_step.state_summary_after.get("active_ticket_fields", [])

    @pytest.mark.asyncio
    async def test_trace_multi_tool_leave_flow(self):
        """Leave flow: check state → update → final response."""
        client = self._mock_client(
            [
                [{"name": "get_active_ticket_state", "args": {}}],
                [
                    {
                        "name": "update_ticket_state",
                        "args": {
                            "fields_json": '{"leave_type": "sick", "start_date": "2026-04-20", "end_date": "2026-04-20", "reason": "fever"}'
                        },
                    }
                ],
                None,
            ]
        )
        agent, _ = self._make_agent(client)
        state = AgentState(session_id="s1")

        _, _, trace = await agent.run_turn(
            "I want sick leave tomorrow for fever", state
        )

        assert trace.total_tool_calls == 2
        assert trace.tool_names() == ["get_active_ticket_state", "update_ticket_state"]

    @pytest.mark.asyncio
    async def test_ticket_creation_step_is_traceable(self):
        """create_leave_ticket step should appear in the trace."""
        client = self._mock_client(
            [
                [
                    {
                        "name": "create_leave_ticket",
                        "args": {},
                    }
                ],
                None,
            ]
        )
        agent, _ = self._make_agent(client, mcp_tool_result="[DEMO_MODE] Ticket LV-001 created successfully.")
        state = AgentState(session_id="s1", authenticated_employee_id="EMP-001")

        _, _, trace = await agent.run_turn("yes confirm", state)

        ticket_step = next(
            (s for s in trace.steps if s.selected_tool == "create_leave_ticket"), None
        )
        assert ticket_step is not None
        assert ticket_step.tool_result_summary is not None
        assert len(ticket_step.tool_result_summary) > 0

    @pytest.mark.asyncio
    async def test_no_raw_chain_of_thought_in_trace(self):
        """Trace fields must not contain raw internal LLM reasoning."""
        client = self._mock_client(
            [
                [{"name": "search_knowledge", "args": {"query": "remote work"}}],
                None,
            ]
        )
        agent, _ = self._make_agent(client)
        state = AgentState(session_id="s1")

        _, _, trace = await agent.run_turn("Can I work remotely?", state)

        # Verify the step trace does not contain raw CoT markers
        for step in trace.steps:
            for field in [step.decision_summary, step.selected_tool_reason, step.tool_result_summary]:
                if field:
                    for marker in ["<think>", "I should", "Let me reason", "I will"]:
                        assert marker not in field, f"Raw CoT in trace field: {field!r}"

    @pytest.mark.asyncio
    async def test_error_captured_in_trace(self):
        """If the LLM call fails, the trace records the error."""
        from internal_policy_assistant.agent.react_agent import ReactAgent
        from internal_policy_assistant.agent.tool_registry import TicketContext
        from internal_policy_assistant.agent.local_tools import create_local_tools
        from internal_policy_assistant.agent.mcp_registry import McpRegistry

        client = MagicMock()
        client.chat.completions.create = AsyncMock(side_effect=Exception("API timeout"))

        ctx = TicketContext()
        mock_registry = MagicMock(spec=McpRegistry)
        mock_registry.get_openai_schemas.return_value = []
        mock_registry.call_tool = AsyncMock(return_value="")
        agent = ReactAgent(client=client, model="m", mcp_registry=mock_registry, local_tools=create_local_tools(ctx), ticket_ctx=ctx)
        state = AgentState(session_id="s1")

        answer, _, trace = await agent.run_turn("hello", state)

        assert trace.error is not None
        assert "API timeout" in trace.error
        assert "error" in answer.lower()
