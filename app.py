"""Chainlit UI for the Internal Policy Agent Assistant.

Launch:
    chainlit run app.py -w

The app bootstraps the ReAct agent on session start, renders evidence cards
for policy answers, shows tool-execution steps, and gates every write action
behind an explicit user confirmation.
"""

from __future__ import annotations

import json
import logging
import pathlib
from typing import Any
from uuid import uuid4

import chainlit as cl

from internal_policy_assistant.agent.agent_state import AgentState
from internal_policy_assistant.agent.react_agent import ReactAgent
from internal_policy_assistant.agent.tool_registry import TicketContext
from internal_policy_assistant.agent.trace_models import AgentRunTrace
from internal_policy_assistant.config import get_settings

logging.basicConfig(level=logging.WARNING)
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Starters — demo prompts shown on first load
# ---------------------------------------------------------------------------

STARTERS = [
    cl.Starter(
        label="Policy Q&A",
        message="What is the annual leave policy and where is it documented?",
        icon="/public/avatars/policy.svg",
    ),
    cl.Starter(
        label="Leave Balance",
        message="How many leave days do I have left?",
        icon="/public/avatars/balance.svg",
    ),
    cl.Starter(
        label="WFH Request",
        message="I'd like to work from home next Friday.",
        icon="/public/avatars/wfh.svg",
    ),
    cl.Starter(
        label="My Tickets",
        message="Show my open tickets.",
        icon="/public/avatars/ticket.svg",
    ),
    cl.Starter(
        label="Pending Approvals",
        message="Do I have any pending approvals?",
        icon="/public/avatars/approval.svg",
    ),
    cl.Starter(
        label="Notifications",
        message="Any missing documents or reminders for me?",
        icon="/public/avatars/notification.svg",
    ),
    cl.Starter(
        label="Compare Policies",
        message="Compare the annual leave and WFH eligibility rules.",
        icon="/public/avatars/compare.svg",
    ),
    cl.Starter(
        label="List Policies",
        message="List all active policy documents.",
        icon="/public/avatars/admin.svg",
    ),
]


# ---------------------------------------------------------------------------
# Bootstrap helpers
# ---------------------------------------------------------------------------


async def _build_agent(settings: Any) -> tuple[ReactAgent, AgentState, TicketContext]:
    """Build the full async ReAct agent with MCP registry."""
    from internal_policy_assistant.agent.local_tools import create_local_tools
    from internal_policy_assistant.agent.mcp_registry import McpRegistry

    api_key = settings.openai_api_key or ""

    # MCP registry — discovers tools from all 6 servers at startup
    mcp_registry = McpRegistry({
        "knowledge": settings.mcp_knowledge_url,
        "employee": settings.mcp_employee_url,
        "ticket": settings.mcp_ticket_url,
        "approval": settings.mcp_approval_url,
        "notify": settings.mcp_notify_url,
        "admin": settings.mcp_admin_url,
    })
    await mcp_registry.initialize()

    # Local ticket-state tools (session-stateful, in-process)
    ticket_ctx = TicketContext()
    local_tools = create_local_tools(ticket_ctx)

    from openai import AsyncOpenAI
    client = AsyncOpenAI(api_key=api_key, base_url=settings.openai_base_url)
    agent = ReactAgent(
        client=client,
        model=settings.openai_chat_model,
        mcp_registry=mcp_registry,
        local_tools=local_tools,
        ticket_ctx=ticket_ctx,
    )

    session_id = str(uuid4())
    state = AgentState(session_id=session_id)
    return agent, state, ticket_ctx


# ---------------------------------------------------------------------------
# Rendering helpers
# ---------------------------------------------------------------------------

_TOOL_ICONS: dict[str, str] = {
    "search_knowledge": "magnifying-glass",
    "compare_policies": "scales",
    "check_leave_balance": "calendar",
    "check_wfh_quota": "house",
    "create_wfh_request": "paper-plane",
    "submit_wfh_request": "check-circle",
    "get_active_ticket_state": "clipboard",
    "update_ticket_state": "pencil",
    "clear_ticket_state": "trash",
    "create_leave_ticket": "check-circle",
    "create_ticket": "paper-plane",
    "submit_ticket": "check-circle",
    "search_tickets": "magnifying-glass",
    "get_ticket_status": "info-circle",
    "get_pending_approvals": "clock",
    "approve_request": "thumbs-up",
    "confirm_approve": "check-circle",
    "reject_request": "thumbs-down",
    "confirm_reject": "x-circle",
    "check_notifications": "bell",
    "send_reminder": "paper-plane",
    "confirm_send_reminder": "check-circle",
    "list_policies": "list",
}


async def _render_tool_steps(trace: AgentRunTrace) -> None:
    """Send Chainlit Step elements for each tool call in the trace."""
    for step_trace in trace.steps:
        if step_trace.selected_tool and not step_trace.is_final:
            tool_name = step_trace.selected_tool
            async with cl.Step(
                name=tool_name,
                type="tool",
            ) as step:
                # Input
                args = step_trace.tool_args or {}
                step.input = json.dumps(args, indent=2) if args else ""

                # Output
                result_text = step_trace.tool_result_summary or "Done"
                step.output = result_text


def _format_evidence_block(text: str) -> str:
    """Extract evidence metadata lines from search_knowledge output and format as markdown."""
    blocks: list[str] = []
    for section in text.split("\n\n---\n\n"):
        lines = section.strip().split("\n", 1)
        if not lines:
            continue
        header = lines[0]
        body = lines[1] if len(lines) > 1 else ""

        # Parse [Source: ... | Policy: ... | Section: ...] header
        if header.startswith("[") and header.endswith("]"):
            meta = header[1:-1]
            parts = [p.strip() for p in meta.split("|")]
            badge_line = " ".join(f"`{p}`" for p in parts)
            blocks.append(f"{badge_line}\n\n{body.strip()}")
        else:
            blocks.append(section.strip())

    return "\n\n---\n\n".join(blocks)


def _has_evidence(text: str) -> bool:
    """Check if the answer contains structured evidence markers."""
    return "[Source:" in text or "Policy:" in text or "[DEMO_MODE]" in text


def _build_answer_elements(answer: str, trace: AgentRunTrace) -> list[cl.Text]:
    """Build optional Text elements for citations."""
    elements: list[cl.Text] = []
    if trace.citations:
        citation_text = "\n".join(f"- {c}" for c in trace.citations)
        elements.append(cl.Text(name="Sources", content=citation_text, display="side"))
    return elements


# ---------------------------------------------------------------------------
# Chainlit event handlers
# ---------------------------------------------------------------------------


@cl.set_starters
async def set_starters() -> list[cl.Starter]:
    return STARTERS


@cl.on_chat_start
async def on_chat_start() -> None:
    """Bootstrap the agent and send a DEMO_MODE welcome banner."""
    settings = get_settings()
    agent, state, ticket_ctx = await _build_agent(settings)

    cl.user_session.set("agent", agent)
    cl.user_session.set("state", state)
    cl.user_session.set("ticket_ctx", ticket_ctx)
    cl.user_session.set("settings", settings)

    # DEMO_MODE banner
    await cl.Message(
        content=(
            "**Internal Policy Agent Assistant** | `DEMO_MODE`\n\n"
            "I can help with policy questions, leave/WFH requests, tickets, "
            "approvals, and notifications.\n\n"
            "*All employee, ticket, and approval data shown is demo/mock data.*"
        ),
    ).send()


@cl.on_message
async def on_message(message: cl.Message) -> None:
    """Process a user message through the ReAct agent."""
    agent: ReactAgent = cl.user_session.get("agent")  # type: ignore[assignment]
    state: AgentState = cl.user_session.get("state")  # type: ignore[assignment]

    # Show thinking indicator
    msg = cl.Message(content="")
    await msg.send()

    # Run agent
    answer, state, trace = await agent.run_turn(message.content, state)
    cl.user_session.set("state", state)

    # Render tool steps
    await _render_tool_steps(trace)

    # Build answer content
    answer_content = answer

    # Add DEMO_MODE indicator for tool-backed answers
    tool_names = trace.tool_names()
    demo_tools = {
        "check_leave_balance", "check_wfh_quota",
        "create_wfh_request", "submit_wfh_request",
        "create_ticket", "submit_ticket", "search_tickets", "get_ticket_status",
        "get_pending_approvals", "approve_request", "confirm_approve",
        "reject_request", "confirm_reject",
        "check_notifications", "send_reminder", "confirm_send_reminder",
        "list_policies",
    }
    uses_demo_tools = bool(set(tool_names) & demo_tools)

    # Format evidence if present
    if any(t in tool_names for t in ("search_knowledge", "compare_policies")):
        # The agent's answer already incorporates evidence — add citation sidebar
        pass

    # Compose final message
    parts: list[str] = []
    if uses_demo_tools:
        parts.append("> *`DEMO_MODE` — data shown is mock/demo data*\n")
    parts.append(answer_content)

    # Citations footer
    if trace.citations:
        parts.append("\n\n**Sources:**")
        for c in trace.citations:
            parts.append(f"- `{c}`")

    msg.content = "\n".join(parts)
    elements = _build_answer_elements(answer, trace)
    if elements:
        msg.elements = elements
    await msg.update()


# ---------------------------------------------------------------------------
# Persistence (logs)
# ---------------------------------------------------------------------------

_trace_log = pathlib.Path("./logs/agent_traces.jsonl")


@cl.on_chat_end
async def on_chat_end() -> None:
    """Log session end."""
    logger.info("Chat session ended")
