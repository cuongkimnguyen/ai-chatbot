"""Unit tests for McpRegistry.

All MCP network calls are mocked — no real servers needed.
"""
from __future__ import annotations

import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from internal_policy_assistant.agent.mcp_registry import McpRegistry


def _make_mcp_tool(name: str, description: str, input_schema: dict | None = None) -> MagicMock:
    tool = MagicMock()
    tool.name = name
    tool.description = description
    tool.inputSchema = input_schema or {"type": "object", "properties": {"query": {"type": "string"}}}
    return tool


def _make_mock_session(tools: list, call_result_text: str = "tool result"):
    mock_session = AsyncMock()
    list_result = MagicMock()
    list_result.tools = tools
    mock_session.list_tools = AsyncMock(return_value=list_result)
    call_result = MagicMock()
    content_item = MagicMock()
    content_item.text = call_result_text
    call_result.content = [content_item]
    mock_session.call_tool = AsyncMock(return_value=call_result)
    mock_session.initialize = AsyncMock()
    return mock_session


@pytest.mark.asyncio
async def test_initialize_discovers_tools():
    tools = [_make_mcp_tool("search_knowledge", "Search policy docs")]
    mock_session = _make_mock_session(tools)

    mock_sse = AsyncMock()
    mock_sse.__aenter__ = AsyncMock(return_value=(AsyncMock(), AsyncMock()))
    mock_sse.__aexit__ = AsyncMock(return_value=None)

    mock_cs = AsyncMock()
    mock_cs.__aenter__ = AsyncMock(return_value=mock_session)
    mock_cs.__aexit__ = AsyncMock(return_value=None)

    with patch("internal_policy_assistant.agent.mcp_registry.sse_client", return_value=mock_sse), \
         patch("internal_policy_assistant.agent.mcp_registry.ClientSession", return_value=mock_cs):
        registry = McpRegistry({"knowledge": "http://localhost:8101/sse"})
        await registry.initialize()

    schemas = registry.get_openai_schemas()
    assert any(s["function"]["name"] == "search_knowledge" for s in schemas)


@pytest.mark.asyncio
async def test_get_openai_schemas_strips_params_for_backend_resolved_tools():
    tools = [_make_mcp_tool("check_leave_balance", "Check leave")]
    mock_session = _make_mock_session(tools)

    mock_sse = AsyncMock()
    mock_sse.__aenter__ = AsyncMock(return_value=(AsyncMock(), AsyncMock()))
    mock_sse.__aexit__ = AsyncMock(return_value=None)

    mock_cs = AsyncMock()
    mock_cs.__aenter__ = AsyncMock(return_value=mock_session)
    mock_cs.__aexit__ = AsyncMock(return_value=None)

    with patch("internal_policy_assistant.agent.mcp_registry.sse_client", return_value=mock_sse), \
         patch("internal_policy_assistant.agent.mcp_registry.ClientSession", return_value=mock_cs):
        registry = McpRegistry({"employee": "http://localhost:8102/sse"})
        await registry.initialize()

    schemas = registry.get_openai_schemas()
    schema = next(s for s in schemas if s["function"]["name"] == "check_leave_balance")
    # Backend-resolved tools must have empty parameters — LLM cannot inject employee_id
    assert schema["function"]["parameters"]["properties"] == {}


@pytest.mark.asyncio
async def test_call_tool_returns_result_text():
    mock_session = _make_mock_session([], call_result_text="15 days remaining")

    mock_sse = AsyncMock()
    mock_sse.__aenter__ = AsyncMock(return_value=(AsyncMock(), AsyncMock()))
    mock_sse.__aexit__ = AsyncMock(return_value=None)

    mock_cs = AsyncMock()
    mock_cs.__aenter__ = AsyncMock(return_value=mock_session)
    mock_cs.__aexit__ = AsyncMock(return_value=None)

    with patch("internal_policy_assistant.agent.mcp_registry.sse_client", return_value=mock_sse), \
         patch("internal_policy_assistant.agent.mcp_registry.ClientSession", return_value=mock_cs):
        registry = McpRegistry({"employee": "http://localhost:8102/sse"})
        registry._tool_to_server["check_leave_balance"] = "http://localhost:8102/sse"

        result = await registry.call_tool("check_leave_balance", {"employee_id": "EMP-001"})

    assert result == "15 days remaining"


@pytest.mark.asyncio
async def test_call_tool_returns_error_for_unknown_tool():
    registry = McpRegistry({})
    result = await registry.call_tool("nonexistent_tool", {})
    assert "Unknown" in result


@pytest.mark.asyncio
async def test_call_tool_handles_exception():
    mock_session = AsyncMock()
    mock_session.initialize = AsyncMock()
    mock_session.call_tool = AsyncMock(side_effect=RuntimeError("server down"))

    mock_sse = AsyncMock()
    mock_sse.__aenter__ = AsyncMock(return_value=(AsyncMock(), AsyncMock()))
    mock_sse.__aexit__ = AsyncMock(return_value=None)

    mock_cs = AsyncMock()
    mock_cs.__aenter__ = AsyncMock(return_value=mock_session)
    mock_cs.__aexit__ = AsyncMock(return_value=None)

    with patch("internal_policy_assistant.agent.mcp_registry.sse_client", return_value=mock_sse), \
         patch("internal_policy_assistant.agent.mcp_registry.ClientSession", return_value=mock_cs):
        registry = McpRegistry({"employee": "http://localhost:8102/sse"})
        registry._tool_to_server["check_leave_balance"] = "http://localhost:8102/sse"

        result = await registry.call_tool("check_leave_balance", {})

    assert "temporarily unavailable" in result
    assert "server down" not in result  # raw exception must not leak
