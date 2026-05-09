"""Unit tests for the async ReactAgent with McpRegistry."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch
import pytest

from internal_policy_assistant.agent.agent_state import AgentState
from internal_policy_assistant.agent.mcp_registry import McpRegistry
from internal_policy_assistant.agent.react_agent import ReactAgent
from internal_policy_assistant.agent.tool_registry import TicketContext
from internal_policy_assistant.agent.local_tools import create_local_tools


def _make_agent(tool_response: str = "policy info") -> tuple[ReactAgent, AgentState]:
    mock_registry = MagicMock(spec=McpRegistry)
    mock_registry.get_openai_schemas.return_value = [
        {"type": "function", "function": {"name": "search_knowledge", "description": "Search", "parameters": {"type": "object", "properties": {"query": {"type": "string"}}}}}
    ]
    mock_registry.call_tool = AsyncMock(return_value=tool_response)

    mock_client = MagicMock()
    # First call: LLM calls search_knowledge tool
    # Second call: LLM returns final answer
    tool_call_msg = MagicMock()
    tool_call_msg.content = None
    tc = MagicMock()
    tc.id = "call_1"
    tc.function.name = "search_knowledge"
    tc.function.arguments = '{"query": "annual leave"}'
    tool_call_msg.tool_calls = [tc]

    final_msg = MagicMock()
    final_msg.content = "Annual leave is 20 days."
    final_msg.tool_calls = None

    resp1 = MagicMock()
    resp1.choices = [MagicMock(message=tool_call_msg)]
    resp1.usage = MagicMock(prompt_tokens=100, completion_tokens=20, total_tokens=120)

    resp2 = MagicMock()
    resp2.choices = [MagicMock(message=final_msg)]
    resp2.usage = MagicMock(prompt_tokens=200, completion_tokens=30, total_tokens=230)

    mock_client.chat.completions.create = MagicMock(side_effect=[resp1, resp2])

    ticket_ctx = TicketContext()
    local_tools = create_local_tools(ticket_ctx)
    agent = ReactAgent(
        client=mock_client,
        model="test-model",
        mcp_registry=mock_registry,
        local_tools=local_tools,
        ticket_ctx=ticket_ctx,
    )
    state = AgentState(session_id="test-session", authenticated_employee_id="EMP-001")
    return agent, state


@pytest.mark.asyncio
async def test_run_turn_calls_tool_and_returns_answer():
    agent, state = _make_agent()
    answer, new_state, trace = await agent.run_turn("What is the annual leave policy?", state)

    assert answer == "Annual leave is 20 days."
    assert new_state.turn_id == 1
    assert any(s.selected_tool == "search_knowledge" for s in trace.steps)


@pytest.mark.asyncio
async def test_run_turn_updates_citations_after_search():
    agent, state = _make_agent(tool_response="[Source: leave_policy.md | Policy: LEAVE-001]\nAnnual leave is 20 days.")
    answer, new_state, trace = await agent.run_turn("What is the annual leave policy?", state)

    assert "leave_policy.md" in new_state.citations[0]


@pytest.mark.asyncio
async def test_local_tool_update_ticket_state():
    agent, state = _make_agent()
    # Simulate LLM calling update_ticket_state
    mock_client = agent.client
    ticket_call_msg = MagicMock()
    ticket_call_msg.content = None
    tc = MagicMock()
    tc.id = "call_2"
    tc.function.name = "update_ticket_state"
    tc.function.arguments = '{"fields_json": "{\\"leave_type\\": \\"annual\\"}"}'
    ticket_call_msg.tool_calls = [tc]

    final_msg = MagicMock()
    final_msg.content = "Got it, leave type is annual."
    final_msg.tool_calls = None

    resp1 = MagicMock()
    resp1.choices = [MagicMock(message=ticket_call_msg)]
    resp1.usage = MagicMock(prompt_tokens=50, completion_tokens=10, total_tokens=60)
    resp2 = MagicMock()
    resp2.choices = [MagicMock(message=final_msg)]
    resp2.usage = MagicMock(prompt_tokens=60, completion_tokens=15, total_tokens=75)

    mock_client.chat.completions.create = MagicMock(side_effect=[resp1, resp2])

    answer, new_state, trace = await agent.run_turn("I want annual leave", state)
    assert new_state.ticket_fields.get("leave_type") == "annual"
