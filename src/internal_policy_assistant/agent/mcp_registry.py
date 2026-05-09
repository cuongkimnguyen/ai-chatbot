"""McpRegistry — discovers and routes calls to all MCP tool servers.

Each server is contacted once at startup to list its tools. At call time,
a fresh SSE connection is opened per call (Phase 1 simplification).

Security: BACKEND_RESOLVED_TOOLS have their parameter schemas stripped so
the LLM can only signal intent, never inject employee_id or action fields.
"""
from __future__ import annotations

import copy
import logging
from typing import Any

from mcp import ClientSession
from mcp.client.sse import sse_client
from mcp.types import Tool

from internal_policy_assistant.agent.agent_constants import BACKEND_RESOLVED_TOOLS

logger = logging.getLogger(__name__)


class McpRegistry:
    """Aggregates tools from multiple MCP servers and routes call_tool() to the right one."""

    def __init__(self, server_configs: dict[str, str]) -> None:
        self._server_configs = server_configs
        self._tool_to_server: dict[str, str] = {}
        self._mcp_tools: list[Tool] = []

    async def initialize(self) -> None:
        """Connect to each server and fetch its tool listing."""
        for server_name, url in self._server_configs.items():
            try:
                async with sse_client(url) as (read, write):
                    async with ClientSession(read, write) as session:
                        await session.initialize()
                        result = await session.list_tools()
                        for tool in result.tools:
                            self._tool_to_server[tool.name] = url
                            self._mcp_tools.append(tool)
                        logger.info(
                            "McpRegistry: loaded %d tools from %s (%s)",
                            len(result.tools), server_name, url,
                        )
            except Exception as exc:
                logger.error(
                    "McpRegistry: failed to connect to %s (%s): %s",
                    server_name, url, exc,
                )

    def get_openai_schemas(self) -> list[dict[str, Any]]:
        """Convert MCP tools to OpenAI function-calling schemas.

        BACKEND_RESOLVED_TOOLS have their parameters stripped — the LLM
        can only select them; params are injected from AgentState.
        """
        schemas: list[dict[str, Any]] = []
        for tool in self._mcp_tools:
            if tool.name in BACKEND_RESOLVED_TOOLS:
                parameters: dict[str, Any] = {"type": "object", "properties": {}}
            else:
                parameters = copy.deepcopy(tool.inputSchema) if tool.inputSchema else {"type": "object", "properties": {}}
                parameters.pop("$schema", None)
                parameters.pop("title", None)

            schemas.append({
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": tool.description or "",
                    "parameters": parameters,
                },
            })
        return schemas

    async def call_tool(self, name: str, args: dict[str, Any]) -> str:
        """Invoke a tool on its owning MCP server and return the text result."""
        url = self._tool_to_server.get(name)
        if url is None:
            return f"Unknown MCP tool: {name!r}"

        try:
            async with sse_client(url) as (read, write):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    result = await session.call_tool(name, args)
                    if result.content:
                        return result.content[0].text
                    return ""
        except Exception as exc:
            logger.exception("McpRegistry: tool %r raised an error", name)
            return f"Tool '{name}' is temporarily unavailable. Please try again."
