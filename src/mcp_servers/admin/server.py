"""Admin MCP server — policy listing."""
from __future__ import annotations
import logging
import os
from mcp.server.fastmcp import FastMCP

logger = logging.getLogger(__name__)


def list_policies_fn(status: str = "") -> str:
    from internal_policy_assistant.tools.admin_tools import list_policies_formatted
    return list_policies_formatted(status)


mcp_server = FastMCP("admin")


@mcp_server.tool()
def list_policies(status: str = "") -> str:
    """List all registered policy documents, optionally filtered by status (active/archived)."""
    return list_policies_fn(status)


if __name__ == "__main__":
    port = int(os.getenv("MCP_ADMIN_PORT", "8106"))
    mcp_server.run(transport="sse", host="0.0.0.0", port=port)
