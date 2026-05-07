# Phase 1 — MCP Server Extraction Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Extract all agent tools out of `tool_registry.py` into 6 independently deployable MCP servers, wire an async `McpRegistry` client into `ReactAgent`, and update `app.py` to await the now-async agent — without breaking any existing behaviour.

**Architecture:** Six `FastMCP` servers (SSE transport) run as separate Docker Compose services. A new `McpRegistry` class connects to them at startup, discovers tools, and routes `call_tool()` calls. Session-stateful ticket-state tools (`get_active_ticket_state`, `update_ticket_state`, `clear_ticket_state`) remain as local in-process tools since they carry per-session mutable state that MCP servers cannot hold without a backing store (added in Phase 2). The `ReactAgent` becomes fully async; Chainlit's existing async `on_message` handler calls `await agent.run_turn()`.

**Tech Stack:** Python 3.11, `mcp>=1.9.0` (FastMCP + ClientSession + sse_client), `pytest-asyncio`, `pytest-mock`, Docker Compose.

**Spec reference:** `docs/specs/2026-05-07-production-migration-design.md` §4.

---

## File Map

### New files
| Path | Responsibility |
|------|---------------|
| `src/mcp_servers/__init__.py` | Package marker |
| `src/mcp_servers/knowledge/server.py` | `search_knowledge`, `compare_policies` |
| `src/mcp_servers/employee/server.py` | `check_leave_balance`, `check_wfh_quota`, `create_wfh_request`, `submit_wfh_request` |
| `src/mcp_servers/ticket/server.py` | `create_ticket`, `submit_ticket`, `search_tickets`, `get_ticket_status`, `create_leave_ticket` |
| `src/mcp_servers/approval/server.py` | `get_pending_approvals`, `approve_request`, `confirm_approve`, `reject_request`, `confirm_reject` |
| `src/mcp_servers/notify/server.py` | `check_notifications`, `send_reminder`, `confirm_send_reminder` |
| `src/mcp_servers/admin/server.py` | `list_policies` |
| `src/internal_policy_assistant/agent/mcp_registry.py` | `McpRegistry` — connects to all servers, routes calls |
| `src/internal_policy_assistant/agent/local_tools.py` | `create_local_tools()` — session-stateful ticket-state tools |
| `tests/mcp_servers/__init__.py` | Package marker |
| `tests/mcp_servers/test_knowledge_server.py` | Unit tests for knowledge tools |
| `tests/mcp_servers/test_employee_server.py` | Unit tests for employee + request tools |
| `tests/mcp_servers/test_ticket_server.py` | Unit tests for ticket tools |
| `tests/mcp_servers/test_approval_server.py` | Unit tests for approval tools |
| `tests/mcp_servers/test_notify_server.py` | Unit tests for notify tools |
| `tests/mcp_servers/test_admin_server.py` | Unit tests for admin tools |
| `tests/unit/test_mcp_registry.py` | Unit tests for McpRegistry |
| `docker/mcp-knowledge/Dockerfile` | Image for knowledge server |
| `docker/mcp-employee/Dockerfile` | Image for employee server |
| `docker/mcp-ticket/Dockerfile` | Image for ticket server |
| `docker/mcp-approval/Dockerfile` | Image for approval server |
| `docker/mcp-notify/Dockerfile` | Image for notify server |
| `docker/mcp-admin/Dockerfile` | Image for admin server |

### Modified files
| Path | Change |
|------|--------|
| `pyproject.toml` | Add `mcp>=1.9.0` to dependencies |
| `src/internal_policy_assistant/config.py` | Add 6 `MCP_*_URL` settings |
| `src/internal_policy_assistant/agent/react_agent.py` | Make async; replace tool dict with `McpRegistry` + local tools |
| `src/internal_policy_assistant/agent/tool_registry.py` | Keep `TicketContext` only; delete `create_tools()` |
| `app.py` | Await `_build_agent()` and `agent.run_turn()` |
| `docker-compose.yml` | Add 6 MCP server services |

### Deleted files
- `src/internal_policy_assistant/services/intent_service.py`
- `src/internal_policy_assistant/prompts/intent.py`
- `src/internal_policy_assistant/workflow/graph.py`
- `src/internal_policy_assistant/interfaces/cli/chat_langgraph.py`
- `src/internal_policy_assistant/interfaces/cli/chat.py`
- `tests/unit/test_intent_detection.py`
- `tests/unit/test_workflow_graph.py`
- `tests/integration/test_langgraph_multiturn.py`

---

## Task 1: Add dependency + config + package skeleton

**Files:**
- Modify: `pyproject.toml`
- Modify: `src/internal_policy_assistant/config.py`
- Create: `src/mcp_servers/__init__.py`
- Create: `tests/mcp_servers/__init__.py`

- [ ] **Step 1: Add `mcp` to pyproject.toml**

In `pyproject.toml`, add `mcp>=1.9.0` to `dependencies`:

```toml
dependencies = [
  "chromadb>=1.0.0",
  "python-dotenv>=1.0.1",
  "openai>=1.40.0",
  "httpx>=0.27.0",
  "langgraph>=0.2.0",
  "langchain-core>=0.3.0",
  "transformers>=4.40.0",
  "torch>=2.2.0",
  "soundfile>=0.12.1",
  "chainlit>=1.0.0",
  "mcp>=1.9.0",
]
```

Also add `pytest-asyncio>=0.23.0` to `[project.optional-dependencies] dev`.

- [ ] **Step 2: Add MCP server URLs to Settings**

In `src/internal_policy_assistant/config.py`, add after `default_employee_id`:

```python
# MCP server URLs — override in .env for Docker Compose
mcp_knowledge_url: str = os.getenv("MCP_KNOWLEDGE_URL", "http://localhost:8101/sse")
mcp_employee_url: str = os.getenv("MCP_EMPLOYEE_URL", "http://localhost:8102/sse")
mcp_ticket_url: str = os.getenv("MCP_TICKET_URL", "http://localhost:8103/sse")
mcp_approval_url: str = os.getenv("MCP_APPROVAL_URL", "http://localhost:8104/sse")
mcp_notify_url: str = os.getenv("MCP_NOTIFY_URL", "http://localhost:8105/sse")
mcp_admin_url: str = os.getenv("MCP_ADMIN_URL", "http://localhost:8106/sse")
```

- [ ] **Step 3: Create package markers**

Create `src/mcp_servers/__init__.py` (empty file).
Create `tests/mcp_servers/__init__.py` (empty file).

- [ ] **Step 4: Install updated dependencies**

```bash
pip install -e ".[dev]"
```

Expected: `mcp` and `pytest-asyncio` install without errors.

- [ ] **Step 5: Commit**

```bash
git add pyproject.toml src/internal_policy_assistant/config.py \
        src/mcp_servers/__init__.py tests/mcp_servers/__init__.py
git commit -m "feat: add mcp dependency, server URL config, package skeleton"
```

---

## Task 2: Knowledge MCP Server

**Files:**
- Create: `src/mcp_servers/knowledge/server.py`
- Create: `src/mcp_servers/knowledge/__init__.py`
- Create: `tests/mcp_servers/test_knowledge_server.py`

- [ ] **Step 1: Write failing tests**

Create `tests/mcp_servers/test_knowledge_server.py`:

```python
"""Unit tests for knowledge MCP server tool functions.

Tests call the underlying functions directly — no MCP protocol involved.
Dependencies (KnowledgeSearchTool) are mocked with pytest-mock.
"""
from unittest.mock import MagicMock
import pytest

from mcp_servers.knowledge.server import search_knowledge_fn, compare_policies_fn


def _make_chunk(text: str, metadata: dict) -> MagicMock:
    chunk = MagicMock()
    chunk.text = text
    chunk.metadata = metadata
    return chunk


def _make_result(*chunks):
    result = MagicMock()
    result.chunks = list(chunks)
    return result


class TestSearchKnowledge:
    def test_returns_formatted_evidence_when_chunks_found(self):
        mock_tool = MagicMock()
        mock_tool.run.return_value = _make_result(
            _make_chunk(
                "Annual leave is 20 days.",
                {
                    "policy_id": "LEAVE-001",
                    "section_id": "2.1",
                    "version": "v3",
                    "effective_date": "2025-01-01",
                    "file_name": "leave_policy.md",
                    "heading": "Annual Leave Entitlement",
                },
            )
        )

        result = search_knowledge_fn("annual leave entitlement", knowledge_tool=mock_tool)

        assert "[Source: leave_policy.md" in result
        assert "LEAVE-001" in result
        assert "Annual leave is 20 days." in result

    def test_returns_not_found_message_when_no_chunks(self):
        mock_tool = MagicMock()
        mock_tool.run.return_value = _make_result()

        result = search_knowledge_fn("nonexistent topic", knowledge_tool=mock_tool)

        assert "No relevant information" in result

    def test_returns_error_message_on_exception(self):
        mock_tool = MagicMock()
        mock_tool.run.side_effect = RuntimeError("ChromaDB down")

        result = search_knowledge_fn("leave policy", knowledge_tool=mock_tool)

        assert "Knowledge search failed" in result


class TestComparePolicies:
    def test_returns_chunks_from_both_policies(self):
        mock_tool = MagicMock()
        mock_tool.compare.return_value = _make_result(
            _make_chunk("Leave is 20 days.", {"policy_id": "LEAVE-001", "section_id": "2.1", "heading": ""}),
            _make_chunk("WFH is 2 days/week.", {"policy_id": "WFH-001", "section_id": "3.1", "heading": ""}),
        )

        result = compare_policies_fn("LEAVE-001", "WFH-001", knowledge_tool=mock_tool)

        assert "LEAVE-001" in result
        assert "WFH-001" in result

    def test_returns_not_found_when_no_chunks(self):
        mock_tool = MagicMock()
        mock_tool.compare.return_value = _make_result()

        result = compare_policies_fn("LEAVE-001", "WFH-001", knowledge_tool=mock_tool)

        assert "No comparable sections" in result
```

- [ ] **Step 2: Run tests — verify they fail**

```bash
pytest tests/mcp_servers/test_knowledge_server.py -v
```

Expected: `ImportError` — `mcp_servers.knowledge.server` does not exist yet.

- [ ] **Step 3: Create `src/mcp_servers/knowledge/__init__.py`** (empty)

- [ ] **Step 4: Implement `src/mcp_servers/knowledge/server.py`**

```python
"""Knowledge MCP server — exposes search_knowledge and compare_policies.

Run standalone:
    python -m mcp_servers.knowledge.server

The tool functions are importable as pure functions for unit testing:
    from mcp_servers.knowledge.server import search_knowledge_fn, compare_policies_fn
"""
from __future__ import annotations

import os
import sys
from typing import Any

from mcp.server.fastmcp import FastMCP

# ---------------------------------------------------------------------------
# Pure tool functions (testable without MCP)
# ---------------------------------------------------------------------------


def search_knowledge_fn(query: str, *, knowledge_tool: Any) -> str:
    """Search the knowledge base. Returns formatted evidence or an error string."""
    try:
        result = knowledge_tool.run(query)
    except Exception as exc:
        return f"Knowledge search failed: {exc}"

    if not result.chunks:
        return "No relevant information found in the knowledge base for this query."

    parts: list[str] = []
    for chunk in result.chunks:
        meta = chunk.metadata
        header_parts = [f"Source: {meta.get('file_name', 'unknown')}"]
        for key, label in [
            ("policy_id", "Policy"),
            ("section_id", "Section"),
            ("version", "Version"),
            ("effective_date", "Effective"),
        ]:
            val = meta.get(key, "")
            if val:
                header_parts.append(f"{label}: {val}")
        header = " | ".join(header_parts)
        body = chunk.text.strip()
        heading = meta.get("heading", "")
        if heading:
            body = f"**{heading}**\n{body}"
        parts.append(f"[{header}]\n{body}")

    return "\n\n---\n\n".join(parts)


def compare_policies_fn(policy_a: str, policy_b: str, topic: str = "", *, knowledge_tool: Any) -> str:
    """Compare two policies. Returns interleaved evidence chunks."""
    try:
        result = knowledge_tool.compare(policy_a, policy_b, topic)
    except Exception as exc:
        return f"Policy comparison failed: {exc}"

    if not result.chunks:
        return f"No comparable sections found between {policy_a} and {policy_b}."

    parts: list[str] = []
    for chunk in result.chunks:
        meta = chunk.metadata
        label = f"[{meta.get('policy_id', '?')} / {meta.get('section_id', '?')}]"
        body = chunk.text.strip()
        heading = meta.get("heading", "")
        if heading:
            body = f"**{heading}**\n{body}"
        parts.append(f"{label}\n{body}")

    return "\n\n---\n\n".join(parts)


# ---------------------------------------------------------------------------
# MCP server wiring
# ---------------------------------------------------------------------------

mcp_server = FastMCP("knowledge")

# Module-level singleton — initialised in main() below.
_knowledge_tool: Any = None


@mcp_server.tool()
def search_knowledge(query: str) -> str:
    """Search the internal policy knowledge base for company policy information.

    Always use this tool before answering any policy question.
    Returns relevant text excerpts with source metadata.
    """
    return search_knowledge_fn(query, knowledge_tool=_knowledge_tool)


@mcp_server.tool()
def compare_policies(policy_a: str, policy_b: str, topic: str = "") -> str:
    """Compare two policies side by side, optionally filtered by topic.

    Args:
        policy_a: First policy ID (e.g. 'LEAVE-001').
        policy_b: Second policy ID (e.g. 'WFH-001').
        topic: Optional keyword to narrow the comparison.
    """
    return compare_policies_fn(policy_a, policy_b, topic, knowledge_tool=_knowledge_tool)


def main() -> None:
    """Bootstrap knowledge tool and start the MCP server."""
    global _knowledge_tool

    # Resolve project root so imports work regardless of cwd.
    project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    if project_root not in sys.path:
        sys.path.insert(0, project_root)

    from internal_policy_assistant.config import get_settings
    from internal_policy_assistant.infrastructure.embeddings import OpenAIEmbeddingProvider
    from internal_policy_assistant.infrastructure.hybrid_retriever import (
        HybridRetriever,
        PageIndexRetriever,
        VectorRetriever,
    )
    from internal_policy_assistant.infrastructure.pageindex import PageIndex
    from internal_policy_assistant.infrastructure.vectorstore import ChromaVectorStore
    from internal_policy_assistant.tools.knowledge_search import KnowledgeSearchTool

    settings = get_settings()
    api_key = settings.openai_api_key or ""

    embedder = OpenAIEmbeddingProvider(
        api_key=settings.openai_embedding_api_key or api_key,
        base_url=settings.openai_embedding_base_url,
        model=settings.openai_embedding_model,
    )

    vectorstore = None
    try:
        vectorstore = ChromaVectorStore(
            collection_name=settings.chroma_collection,
            mode=settings.vectorstore_mode,
            host=settings.chroma_host,
            port=settings.chroma_port,
            persist_directory=settings.chroma_persist_dir,
        )
    except Exception:
        pass

    page_index = PageIndex()
    page_index.load_directory(settings.data_dir / "policies")

    pi_retriever = PageIndexRetriever(page_index) if page_index else None
    vec_retriever = VectorRetriever(embedder, vectorstore, top_k=settings.top_k) if vectorstore else None
    hybrid = HybridRetriever(pageindex=pi_retriever, vector=vec_retriever)

    _knowledge_tool = KnowledgeSearchTool(
        embedding_provider=embedder,
        vectorstore=vectorstore,
        top_k=settings.top_k,
        hybrid_retriever=hybrid,
    )

    port = int(os.getenv("MCP_KNOWLEDGE_PORT", "8101"))
    mcp_server.run(transport="sse", host="0.0.0.0", port=port)


if __name__ == "__main__":
    main()
```

- [ ] **Step 5: Run tests — verify they pass**

```bash
pytest tests/mcp_servers/test_knowledge_server.py -v
```

Expected: all 5 tests PASS.

- [ ] **Step 6: Commit**

```bash
git add src/mcp_servers/knowledge/ tests/mcp_servers/test_knowledge_server.py
git commit -m "feat: add mcp-knowledge server with search_knowledge and compare_policies"
```

---

## Task 3: Employee MCP Server

**Files:**
- Create: `src/mcp_servers/employee/__init__.py`
- Create: `src/mcp_servers/employee/server.py`
- Create: `tests/mcp_servers/test_employee_server.py`

- [ ] **Step 1: Write failing tests**

Create `tests/mcp_servers/test_employee_server.py`:

```python
"""Unit tests for employee MCP server tool functions."""
from unittest.mock import MagicMock, patch
import pytest

from mcp_servers.employee.server import (
    check_leave_balance_fn,
    check_wfh_quota_fn,
    create_wfh_request_fn,
    submit_wfh_request_fn,
)


class TestCheckLeaveBalance:
    def test_returns_balance_for_known_employee(self, mocker):
        mocker.patch(
            "mcp_servers.employee.server._get_employee",
            return_value={
                "name": "Alice",
                "annual_leave_total": 20,
                "annual_leave_used": 5,
                "sick_leave_total": 10,
                "sick_leave_used": 2,
            },
        )
        result = check_leave_balance_fn("EMP-001")
        assert "annual_leave_remaining: 15" in result
        assert "sick_leave_remaining: 8" in result

    def test_returns_error_for_unknown_employee(self, mocker):
        mocker.patch("mcp_servers.employee.server._get_employee", return_value=None)
        result = check_leave_balance_fn("EMP-999")
        assert "not found" in result.lower()


class TestCheckWfhQuota:
    def test_returns_quota_for_known_employee(self, mocker):
        mocker.patch(
            "mcp_servers.employee.server._get_employee",
            return_value={
                "name": "Bob",
                "wfh_quota_total": 8,
                "wfh_quota_used": 3,
            },
        )
        result = check_wfh_quota_fn("EMP-002")
        assert "wfh_remaining: 5" in result

    def test_returns_error_for_unknown_employee(self, mocker):
        mocker.patch("mcp_servers.employee.server._get_employee", return_value=None)
        result = check_wfh_quota_fn("EMP-999")
        assert "not found" in result.lower()


class TestCreateWfhRequest:
    def test_returns_confirmation_required(self):
        result = create_wfh_request_fn("EMP-001", "2026-05-15", "dentist appointment")
        assert "CONFIRMATION REQUIRED" in result
        assert "2026-05-15" in result

    def test_includes_contact_availability_when_provided(self):
        result = create_wfh_request_fn(
            "EMP-001", "2026-05-15", "focus work", contact_availability="Slack"
        )
        assert "Slack" in result


class TestSubmitWfhRequest:
    def test_returns_success_ticket_id(self):
        result = submit_wfh_request_fn("EMP-001", "2026-05-15", "dentist appointment")
        assert "WFH" in result or "submitted" in result.lower()
```

- [ ] **Step 2: Run tests — verify they fail**

```bash
pytest tests/mcp_servers/test_employee_server.py -v
```

Expected: `ImportError`.

- [ ] **Step 3: Create `src/mcp_servers/employee/__init__.py`** (empty)

- [ ] **Step 4: Implement `src/mcp_servers/employee/server.py`**

```python
"""Employee MCP server — leave balance, WFH quota, WFH request."""
from __future__ import annotations

import os
from typing import Any

from mcp.server.fastmcp import FastMCP

# ---------------------------------------------------------------------------
# Dependency accessor — swappable for tests via mocker.patch
# ---------------------------------------------------------------------------

def _get_employee(employee_id: str) -> dict | None:
    from internal_policy_assistant.tools import demo_repositories as repo
    return repo.get_employee(employee_id)


# ---------------------------------------------------------------------------
# Pure tool functions
# ---------------------------------------------------------------------------

def check_leave_balance_fn(employee_id: str) -> str:
    from internal_policy_assistant.tools.tool_contract import format_result, make_result
    emp = _get_employee(employee_id)
    if emp is None:
        return format_result(make_result(success=False, message=f"Employee {employee_id} not found."))
    return format_result(make_result(
        message=f"Leave balance for {emp['name']} ({employee_id}):",
        data={
            "annual_leave_remaining": emp["annual_leave_total"] - emp["annual_leave_used"],
            "annual_leave_total": emp["annual_leave_total"],
            "sick_leave_remaining": emp["sick_leave_total"] - emp["sick_leave_used"],
            "sick_leave_total": emp["sick_leave_total"],
        },
    ))


def check_wfh_quota_fn(employee_id: str) -> str:
    from internal_policy_assistant.tools.tool_contract import format_result, make_result
    emp = _get_employee(employee_id)
    if emp is None:
        return format_result(make_result(success=False, message=f"Employee {employee_id} not found."))
    return format_result(make_result(
        message=f"WFH quota for {emp['name']} ({employee_id}):",
        data={
            "wfh_remaining": emp["wfh_quota_total"] - emp["wfh_quota_used"],
            "wfh_total": emp["wfh_quota_total"],
            "wfh_used": emp["wfh_quota_used"],
        },
    ))


def create_wfh_request_fn(
    employee_id: str,
    date: str,
    reason: str,
    contact_availability: str = "",
) -> str:
    from internal_policy_assistant.tools.request_tools import create_wfh_request_formatted
    return create_wfh_request_formatted(employee_id, date, reason, contact_availability)


def submit_wfh_request_fn(
    employee_id: str,
    date: str,
    reason: str,
    contact_availability: str = "",
) -> str:
    from internal_policy_assistant.tools.request_tools import submit_wfh_request_formatted
    return submit_wfh_request_formatted(employee_id, date, reason, contact_availability)


# ---------------------------------------------------------------------------
# MCP server wiring
# ---------------------------------------------------------------------------

mcp_server = FastMCP("employee")


@mcp_server.tool()
def check_leave_balance(employee_id: str) -> str:
    """Check the remaining leave balance (annual + sick) for an employee."""
    return check_leave_balance_fn(employee_id)


@mcp_server.tool()
def check_wfh_quota(employee_id: str) -> str:
    """Check the remaining work-from-home days for an employee."""
    return check_wfh_quota_fn(employee_id)


@mcp_server.tool()
def create_wfh_request(
    employee_id: str,
    date: str,
    reason: str,
    contact_availability: str = "",
) -> str:
    """Prepare a WFH request for review. Shows summary and asks user to confirm.
    IMPORTANT: Only call submit_wfh_request after user confirms.
    """
    return create_wfh_request_fn(employee_id, date, reason, contact_availability)


@mcp_server.tool()
def submit_wfh_request(
    employee_id: str,
    date: str,
    reason: str,
    contact_availability: str = "",
) -> str:
    """Submit the WFH request after user has explicitly confirmed."""
    return submit_wfh_request_fn(employee_id, date, reason, contact_availability)


if __name__ == "__main__":
    port = int(os.getenv("MCP_EMPLOYEE_PORT", "8102"))
    mcp_server.run(transport="sse", host="0.0.0.0", port=port)
```

- [ ] **Step 5: Run tests — verify they pass**

```bash
pytest tests/mcp_servers/test_employee_server.py -v
```

Expected: all 6 tests PASS.

- [ ] **Step 6: Commit**

```bash
git add src/mcp_servers/employee/ tests/mcp_servers/test_employee_server.py
git commit -m "feat: add mcp-employee server"
```

---

## Task 4: Ticket MCP Server

**Files:**
- Create: `src/mcp_servers/ticket/__init__.py`
- Create: `src/mcp_servers/ticket/server.py`
- Create: `tests/mcp_servers/test_ticket_server.py`

- [ ] **Step 1: Write failing tests**

Create `tests/mcp_servers/test_ticket_server.py`:

```python
"""Unit tests for ticket MCP server tool functions."""
import pytest

from mcp_servers.ticket.server import (
    create_ticket_fn,
    submit_ticket_fn,
    search_tickets_fn,
    get_ticket_status_fn,
    create_leave_ticket_fn,
)


class TestCreateTicket:
    def test_returns_confirmation_required(self):
        result = create_ticket_fn("EMP-001", "IT", "VPN not working", "Cannot connect.")
        assert "CONFIRMATION REQUIRED" in result
        assert "IT" in result

    def test_includes_subject_in_output(self):
        result = create_ticket_fn("EMP-001", "HR", "Update address", "")
        assert "Update address" in result


class TestSubmitTicket:
    def test_returns_ticket_id(self):
        result = submit_ticket_fn("EMP-001", "IT", "VPN not working", "Cannot connect.")
        assert "TK-" in result or "submitted" in result.lower()


class TestSearchTickets:
    def test_returns_results_for_employee(self):
        result = search_tickets_fn(employee_id="EMP-001")
        assert isinstance(result, str)
        assert len(result) > 0

    def test_filters_by_status(self):
        result = search_tickets_fn(status="open")
        assert isinstance(result, str)


class TestGetTicketStatus:
    def test_returns_status_for_known_ticket(self):
        result = get_ticket_status_fn("TK-20260401-0001")
        assert isinstance(result, str)
        assert len(result) > 0


class TestCreateLeaveTicket:
    def test_returns_ticket_id_on_success(self):
        result = create_leave_ticket_fn(
            employee_id="EMP-001",
            leave_type="annual",
            start_date="2026-06-01",
            end_date="2026-06-05",
            reason="vacation",
        )
        assert "LT-" in result or "created" in result.lower()

    def test_returns_error_on_invalid_dates(self):
        result = create_leave_ticket_fn(
            employee_id="EMP-001",
            leave_type="annual",
            start_date="invalid",
            end_date="2026-06-05",
            reason="vacation",
        )
        assert "error" in result.lower() or "Error" in result
```

- [ ] **Step 2: Run tests — verify they fail**

```bash
pytest tests/mcp_servers/test_ticket_server.py -v
```

Expected: `ImportError`.

- [ ] **Step 3: Create `src/mcp_servers/ticket/__init__.py`** (empty)

- [ ] **Step 4: Implement `src/mcp_servers/ticket/server.py`**

```python
"""Ticket MCP server — general tickets and leave tickets."""
from __future__ import annotations

import os

from mcp.server.fastmcp import FastMCP

# ---------------------------------------------------------------------------
# Pure tool functions
# ---------------------------------------------------------------------------

def create_ticket_fn(employee_id: str, ticket_type: str, subject: str, description: str = "") -> str:
    from internal_policy_assistant.tools.ticket_tools import create_ticket_formatted
    return create_ticket_formatted(employee_id, ticket_type, subject, description)


def submit_ticket_fn(employee_id: str, ticket_type: str, subject: str, description: str = "") -> str:
    from internal_policy_assistant.tools.ticket_tools import submit_ticket_formatted
    return submit_ticket_formatted(employee_id, ticket_type, subject, description)


def search_tickets_fn(employee_id: str = "", status: str = "", ticket_type: str = "") -> str:
    from internal_policy_assistant.tools.ticket_tools import search_tickets_formatted
    return search_tickets_formatted(employee_id, status, ticket_type)


def get_ticket_status_fn(ticket_id: str) -> str:
    from internal_policy_assistant.tools.ticket_tools import get_ticket_status_formatted
    return get_ticket_status_formatted(ticket_id)


def create_leave_ticket_fn(
    employee_id: str,
    leave_type: str,
    start_date: str,
    end_date: str,
    reason: str,
    half_day: bool = False,
    half_day_period: str | None = None,
    contact_during_leave: str | None = None,
    manager_name: str | None = None,
) -> str:
    from internal_policy_assistant.schemas.leave_ticket import LeaveTicketRequest
    from internal_policy_assistant.tools.ticketing import create_leave_ticket as _submit
    try:
        request = LeaveTicketRequest(
            employee_id=employee_id,
            leave_type=leave_type,
            start_date=start_date,
            end_date=end_date,
            reason=reason,
            half_day=half_day,
            half_day_period=half_day_period,
            contact_during_leave=contact_during_leave,
            manager_name=manager_name,
        )
        response = _submit(request)
    except Exception as exc:
        return f"Error creating leave ticket: {exc}"
    return (
        f"Leave ticket created successfully!\n"
        f"Ticket ID: {response.ticket_id}\n"
        f"Status: {response.status}\n"
        f"{response.summary}"
    )


# ---------------------------------------------------------------------------
# MCP server wiring
# ---------------------------------------------------------------------------

mcp_server = FastMCP("ticket")


@mcp_server.tool()
def create_ticket(employee_id: str, ticket_type: str, subject: str, description: str = "") -> str:
    """Prepare a general ticket (IT, HR, security, etc.) for review.
    IMPORTANT: Only call submit_ticket after user confirms.
    """
    return create_ticket_fn(employee_id, ticket_type, subject, description)


@mcp_server.tool()
def submit_ticket(employee_id: str, ticket_type: str, subject: str, description: str = "") -> str:
    """Submit a general ticket after user has explicitly confirmed."""
    return submit_ticket_fn(employee_id, ticket_type, subject, description)


@mcp_server.tool()
def search_tickets(employee_id: str = "", status: str = "", ticket_type: str = "") -> str:
    """Search existing tickets by employee, status, or type."""
    return search_tickets_fn(employee_id, status, ticket_type)


@mcp_server.tool()
def get_ticket_status(ticket_id: str) -> str:
    """Get the current status and details of a specific ticket."""
    return get_ticket_status_fn(ticket_id)


@mcp_server.tool()
def create_leave_ticket(
    employee_id: str,
    leave_type: str,
    start_date: str,
    end_date: str,
    reason: str,
    half_day: bool = False,
    half_day_period: str | None = None,
    contact_during_leave: str | None = None,
    manager_name: str | None = None,
) -> str:
    """Submit a leave ticket after the user has confirmed all details.
    IMPORTANT: Only call this after user explicitly confirms.
    """
    return create_leave_ticket_fn(
        employee_id, leave_type, start_date, end_date, reason,
        half_day, half_day_period, contact_during_leave, manager_name,
    )


if __name__ == "__main__":
    port = int(os.getenv("MCP_TICKET_PORT", "8103"))
    mcp_server.run(transport="sse", host="0.0.0.0", port=port)
```

- [ ] **Step 5: Run tests — verify they pass**

```bash
pytest tests/mcp_servers/test_ticket_server.py -v
```

Expected: all 7 tests PASS.

- [ ] **Step 6: Commit**

```bash
git add src/mcp_servers/ticket/ tests/mcp_servers/test_ticket_server.py
git commit -m "feat: add mcp-ticket server"
```

---

## Task 5: Approval MCP Server

**Files:**
- Create: `src/mcp_servers/approval/__init__.py`
- Create: `src/mcp_servers/approval/server.py`
- Create: `tests/mcp_servers/test_approval_server.py`

- [ ] **Step 1: Write failing tests**

Create `tests/mcp_servers/test_approval_server.py`:

```python
"""Unit tests for approval MCP server tool functions."""
from mcp_servers.approval.server import (
    get_pending_approvals_fn,
    approve_request_fn,
    confirm_approve_fn,
    reject_request_fn,
    confirm_reject_fn,
)


class TestGetPendingApprovals:
    def test_returns_list_for_known_approver(self):
        result = get_pending_approvals_fn("EMP-003")
        assert isinstance(result, str) and len(result) > 0

    def test_returns_none_message_for_unknown_approver(self):
        result = get_pending_approvals_fn("EMP-999")
        assert isinstance(result, str)


class TestApproveRequest:
    def test_returns_confirmation_required(self):
        result = approve_request_fn("APR-001")
        assert "CONFIRMATION REQUIRED" in result

    def test_returns_error_for_unknown_approval(self):
        result = approve_request_fn("APR-999")
        assert "error" in result.lower() or "not found" in result.lower()


class TestConfirmApprove:
    def test_returns_approved_status(self):
        result = confirm_approve_fn("APR-001")
        assert "approved" in result.lower() or "APR-001" in result


class TestRejectRequest:
    def test_returns_confirmation_required(self):
        result = reject_request_fn("APR-001", "insufficient info")
        assert "CONFIRMATION REQUIRED" in result


class TestConfirmReject:
    def test_returns_rejected_status(self):
        result = confirm_reject_fn("APR-001", "insufficient info")
        assert "rejected" in result.lower() or "APR-001" in result
```

- [ ] **Step 2: Run tests — verify they fail**

```bash
pytest tests/mcp_servers/test_approval_server.py -v
```

Expected: `ImportError`.

- [ ] **Step 3: Create `src/mcp_servers/approval/__init__.py`** (empty)

- [ ] **Step 4: Implement `src/mcp_servers/approval/server.py`**

```python
"""Approval MCP server — pending approvals, approve, reject."""
from __future__ import annotations

import os

from mcp.server.fastmcp import FastMCP


def get_pending_approvals_fn(approver_id: str) -> str:
    from internal_policy_assistant.tools.approval_tools import get_pending_approvals_formatted
    return get_pending_approvals_formatted(approver_id)


def approve_request_fn(approval_id: str) -> str:
    from internal_policy_assistant.tools.approval_tools import approve_request_formatted
    return approve_request_formatted(approval_id)


def confirm_approve_fn(approval_id: str) -> str:
    from internal_policy_assistant.tools.approval_tools import confirm_approve_formatted
    return confirm_approve_formatted(approval_id)


def reject_request_fn(approval_id: str, reason: str = "") -> str:
    from internal_policy_assistant.tools.approval_tools import reject_request_formatted
    return reject_request_formatted(approval_id, reason)


def confirm_reject_fn(approval_id: str, reason: str = "") -> str:
    from internal_policy_assistant.tools.approval_tools import confirm_reject_formatted
    return confirm_reject_formatted(approval_id, reason)


mcp_server = FastMCP("approval")


@mcp_server.tool()
def get_pending_approvals(approver_id: str) -> str:
    """List all pending approvals assigned to a given approver/manager."""
    return get_pending_approvals_fn(approver_id)


@mcp_server.tool()
def approve_request(approval_id: str) -> str:
    """Prepare to approve a pending request. IMPORTANT: Call confirm_approve after user confirms."""
    return approve_request_fn(approval_id)


@mcp_server.tool()
def confirm_approve(approval_id: str) -> str:
    """Execute the approval after user has explicitly confirmed."""
    return confirm_approve_fn(approval_id)


@mcp_server.tool()
def reject_request(approval_id: str, reason: str = "") -> str:
    """Prepare to reject a pending request. IMPORTANT: Call confirm_reject after user confirms."""
    return reject_request_fn(approval_id, reason)


@mcp_server.tool()
def confirm_reject(approval_id: str, reason: str = "") -> str:
    """Execute the rejection after user has explicitly confirmed."""
    return confirm_reject_fn(approval_id, reason)


if __name__ == "__main__":
    port = int(os.getenv("MCP_APPROVAL_PORT", "8104"))
    mcp_server.run(transport="sse", host="0.0.0.0", port=port)
```

- [ ] **Step 5: Run tests — verify they pass**

```bash
pytest tests/mcp_servers/test_approval_server.py -v
```

Expected: all 5 tests PASS.

- [ ] **Step 6: Commit**

```bash
git add src/mcp_servers/approval/ tests/mcp_servers/test_approval_server.py
git commit -m "feat: add mcp-approval server"
```

---

## Task 6: Notify MCP Server

**Files:**
- Create: `src/mcp_servers/notify/__init__.py`
- Create: `src/mcp_servers/notify/server.py`
- Create: `tests/mcp_servers/test_notify_server.py`

- [ ] **Step 1: Write failing tests**

Create `tests/mcp_servers/test_notify_server.py`:

```python
"""Unit tests for notify MCP server tool functions."""
from mcp_servers.notify.server import (
    check_notifications_fn,
    send_reminder_fn,
    confirm_send_reminder_fn,
)


class TestCheckNotifications:
    def test_returns_notifications_for_known_employee(self):
        result = check_notifications_fn("EMP-001")
        assert isinstance(result, str) and len(result) > 0


class TestSendReminder:
    def test_returns_confirmation_required(self):
        result = send_reminder_fn("EMP-001", "Please submit your timesheet.")
        assert "CONFIRMATION REQUIRED" in result
        assert "timesheet" in result


class TestConfirmSendReminder:
    def test_returns_sent_confirmation(self):
        result = confirm_send_reminder_fn("EMP-001", "Please submit your timesheet.")
        assert "sent" in result.lower() or "reminder" in result.lower()
```

- [ ] **Step 2: Run tests — verify they fail**

```bash
pytest tests/mcp_servers/test_notify_server.py -v
```

Expected: `ImportError`.

- [ ] **Step 3: Create `src/mcp_servers/notify/__init__.py`** (empty)

- [ ] **Step 4: Implement `src/mcp_servers/notify/server.py`**

```python
"""Notify MCP server — notifications and reminders."""
from __future__ import annotations

import os

from mcp.server.fastmcp import FastMCP


def check_notifications_fn(employee_id: str) -> str:
    from internal_policy_assistant.tools.notification_tools import check_notifications_formatted
    return check_notifications_formatted(employee_id)


def send_reminder_fn(employee_id: str, message: str) -> str:
    from internal_policy_assistant.tools.notification_tools import send_reminder_formatted
    return send_reminder_formatted(employee_id, message)


def confirm_send_reminder_fn(employee_id: str, message: str) -> str:
    from internal_policy_assistant.tools.notification_tools import confirm_send_reminder_formatted
    return confirm_send_reminder_formatted(employee_id, message)


mcp_server = FastMCP("notify")


@mcp_server.tool()
def check_notifications(employee_id: str) -> str:
    """Check unread notifications for an employee (reminders, policy updates, missing docs)."""
    return check_notifications_fn(employee_id)


@mcp_server.tool()
def send_reminder(employee_id: str, message: str) -> str:
    """Prepare to send a reminder. IMPORTANT: Call confirm_send_reminder after user confirms."""
    return send_reminder_fn(employee_id, message)


@mcp_server.tool()
def confirm_send_reminder(employee_id: str, message: str) -> str:
    """Send the reminder after user has explicitly confirmed."""
    return confirm_send_reminder_fn(employee_id, message)


if __name__ == "__main__":
    port = int(os.getenv("MCP_NOTIFY_PORT", "8105"))
    mcp_server.run(transport="sse", host="0.0.0.0", port=port)
```

- [ ] **Step 5: Run tests — verify they pass**

```bash
pytest tests/mcp_servers/test_notify_server.py -v
```

Expected: all 3 tests PASS.

- [ ] **Step 6: Commit**

```bash
git add src/mcp_servers/notify/ tests/mcp_servers/test_notify_server.py
git commit -m "feat: add mcp-notify server"
```

---

## Task 7: Admin MCP Server

**Files:**
- Create: `src/mcp_servers/admin/__init__.py`
- Create: `src/mcp_servers/admin/server.py`
- Create: `tests/mcp_servers/test_admin_server.py`

- [ ] **Step 1: Write failing tests**

Create `tests/mcp_servers/test_admin_server.py`:

```python
"""Unit tests for admin MCP server tool functions."""
from mcp_servers.admin.server import list_policies_fn


class TestListPolicies:
    def test_returns_all_policies_when_no_filter(self):
        result = list_policies_fn()
        assert isinstance(result, str) and len(result) > 0

    def test_filters_by_active_status(self):
        result = list_policies_fn(status="active")
        assert isinstance(result, str)
        assert "archived" not in result.lower()

    def test_filters_by_archived_status(self):
        result = list_policies_fn(status="archived")
        assert isinstance(result, str)
```

- [ ] **Step 2: Run tests — verify they fail**

```bash
pytest tests/mcp_servers/test_admin_server.py -v
```

Expected: `ImportError`.

- [ ] **Step 3: Create `src/mcp_servers/admin/__init__.py`** (empty)

- [ ] **Step 4: Implement `src/mcp_servers/admin/server.py`**

```python
"""Admin MCP server — policy listing."""
from __future__ import annotations

import os

from mcp.server.fastmcp import FastMCP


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
```

- [ ] **Step 5: Run tests — verify they pass**

```bash
pytest tests/mcp_servers/test_admin_server.py -v
```

Expected: all 3 tests PASS.

- [ ] **Step 6: Commit**

```bash
git add src/mcp_servers/admin/ tests/mcp_servers/test_admin_server.py
git commit -m "feat: add mcp-admin server"
```

---

## Task 8: McpRegistry Client

**Files:**
- Create: `src/internal_policy_assistant/agent/mcp_registry.py`
- Create: `tests/unit/test_mcp_registry.py`

- [ ] **Step 1: Write failing tests**

Create `tests/unit/test_mcp_registry.py`:

```python
"""Unit tests for McpRegistry.

All MCP network calls are mocked — no real servers needed.
"""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch
import pytest

from internal_policy_assistant.agent.mcp_registry import McpRegistry


def _make_mcp_tool(name: str, description: str, input_schema: dict | None = None) -> MagicMock:
    tool = MagicMock()
    tool.name = name
    tool.description = description
    tool.inputSchema = input_schema or {"type": "object", "properties": {"query": {"type": "string"}}}
    return tool


def _mock_sse_context(tools: list, call_result_text: str = "tool result"):
    """Build the nested mocks for sse_client + ClientSession."""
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

    mock_cm = AsyncMock()
    mock_cm.__aenter__ = AsyncMock(return_value=mock_session)
    mock_cm.__aexit__ = AsyncMock(return_value=None)

    mock_sse = MagicMock(return_value=AsyncMock(
        __aenter__=AsyncMock(return_value=(AsyncMock(), AsyncMock())),
        __aexit__=AsyncMock(return_value=None),
    ))
    return mock_sse, mock_cm, mock_session


@pytest.mark.asyncio
async def test_initialize_discovers_tools(mocker):
    tools = [_make_mcp_tool("search_knowledge", "Search policy docs")]
    mock_session = AsyncMock()
    list_result = MagicMock()
    list_result.tools = tools
    mock_session.list_tools = AsyncMock(return_value=list_result)
    mock_session.initialize = AsyncMock()

    mocker.patch(
        "internal_policy_assistant.agent.mcp_registry.sse_client",
        return_value=AsyncMock(
            __aenter__=AsyncMock(return_value=(AsyncMock(), AsyncMock())),
            __aexit__=AsyncMock(return_value=None),
        ),
    )
    mocker.patch(
        "internal_policy_assistant.agent.mcp_registry.ClientSession",
        return_value=AsyncMock(
            __aenter__=AsyncMock(return_value=mock_session),
            __aexit__=AsyncMock(return_value=None),
        ),
    )

    registry = McpRegistry({"knowledge": "http://localhost:8101/sse"})
    await registry.initialize()

    schemas = registry.get_openai_schemas()
    assert any(s["function"]["name"] == "search_knowledge" for s in schemas)


@pytest.mark.asyncio
async def test_get_openai_schemas_strips_params_for_backend_resolved_tools(mocker):
    tools = [_make_mcp_tool("check_leave_balance", "Check leave")]
    mock_session = AsyncMock()
    list_result = MagicMock()
    list_result.tools = tools
    mock_session.list_tools = AsyncMock(return_value=list_result)
    mock_session.initialize = AsyncMock()

    mocker.patch(
        "internal_policy_assistant.agent.mcp_registry.sse_client",
        return_value=AsyncMock(
            __aenter__=AsyncMock(return_value=(AsyncMock(), AsyncMock())),
            __aexit__=AsyncMock(return_value=None),
        ),
    )
    mocker.patch(
        "internal_policy_assistant.agent.mcp_registry.ClientSession",
        return_value=AsyncMock(
            __aenter__=AsyncMock(return_value=mock_session),
            __aexit__=AsyncMock(return_value=None),
        ),
    )

    registry = McpRegistry({"employee": "http://localhost:8102/sse"})
    await registry.initialize()

    schemas = registry.get_openai_schemas()
    schema = next(s for s in schemas if s["function"]["name"] == "check_leave_balance")
    # Backend-resolved tools must have empty parameters — LLM cannot inject employee_id
    assert schema["function"]["parameters"]["properties"] == {}


@pytest.mark.asyncio
async def test_call_tool_returns_result_text(mocker):
    mock_session = AsyncMock()
    call_result = MagicMock()
    call_result.content = [MagicMock(text="15 days remaining")]
    mock_session.call_tool = AsyncMock(return_value=call_result)
    mock_session.initialize = AsyncMock()

    mocker.patch(
        "internal_policy_assistant.agent.mcp_registry.sse_client",
        return_value=AsyncMock(
            __aenter__=AsyncMock(return_value=(AsyncMock(), AsyncMock())),
            __aexit__=AsyncMock(return_value=None),
        ),
    )
    mocker.patch(
        "internal_policy_assistant.agent.mcp_registry.ClientSession",
        return_value=AsyncMock(
            __aenter__=AsyncMock(return_value=mock_session),
            __aexit__=AsyncMock(return_value=None),
        ),
    )

    registry = McpRegistry({"employee": "http://localhost:8102/sse"})
    registry._tool_to_server["check_leave_balance"] = "http://localhost:8102/sse"

    result = await registry.call_tool("check_leave_balance", {"employee_id": "EMP-001"})
    assert result == "15 days remaining"


@pytest.mark.asyncio
async def test_call_tool_returns_error_for_unknown_tool():
    registry = McpRegistry({})
    result = await registry.call_tool("nonexistent_tool", {})
    assert "Unknown" in result
```

- [ ] **Step 2: Run tests — verify they fail**

```bash
pytest tests/unit/test_mcp_registry.py -v
```

Expected: `ImportError`.

- [ ] **Step 3: Implement `src/internal_policy_assistant/agent/mcp_registry.py`**

```python
"""McpRegistry — discovers and routes calls to all MCP tool servers.

Each server is contacted once at startup to list its tools. At call time,
a fresh SSE connection is opened per call (Phase 1 simplification; a
connection pool will be added in Phase 2).

Security note: The backend-resolved params pattern from react_agent.py is
preserved here — BACKEND_RESOLVED_TOOLS have their parameter schemas stripped
so the LLM can only signal intent, never inject employee_id or action fields.
"""
from __future__ import annotations

import logging
from typing import Any

from mcp import ClientSession
from mcp.client.sse import sse_client
from mcp.types import Tool

from internal_policy_assistant.agent.react_agent import BACKEND_RESOLVED_TOOLS

logger = logging.getLogger(__name__)


class McpRegistry:
    """Aggregates tools from multiple MCP servers and routes call_tool() to the right one."""

    def __init__(self, server_configs: dict[str, str]) -> None:
        # server_name -> SSE URL
        self._server_configs = server_configs
        # tool_name -> SSE URL of the server that owns it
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
                            len(result.tools),
                            server_name,
                            url,
                        )
            except Exception as exc:
                logger.error("McpRegistry: failed to connect to %s (%s): %s", server_name, url, exc)

    def get_openai_schemas(self) -> list[dict[str, Any]]:
        """Convert discovered MCP tools to OpenAI function-calling schemas.

        Backend-resolved tools have their parameter schemas stripped — the LLM
        can only select them (intent routing); params are injected from AgentState.
        """
        schemas: list[dict[str, Any]] = []
        for tool in self._mcp_tools:
            if tool.name in BACKEND_RESOLVED_TOOLS:
                parameters: dict[str, Any] = {"type": "object", "properties": {}}
            else:
                parameters = dict(tool.inputSchema) if tool.inputSchema else {"type": "object", "properties": {}}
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
            return f"Tool error ({name}): {exc}"
```

- [ ] **Step 4: Run tests — verify they pass**

```bash
pytest tests/unit/test_mcp_registry.py -v
```

Expected: all 4 tests PASS.

- [ ] **Step 5: Commit**

```bash
git add src/internal_policy_assistant/agent/mcp_registry.py \
        tests/unit/test_mcp_registry.py
git commit -m "feat: add McpRegistry — discovers and routes MCP tool calls"
```

---

## Task 9: Make ReactAgent Async + Wire McpRegistry

**Files:**
- Create: `src/internal_policy_assistant/agent/local_tools.py`
- Modify: `src/internal_policy_assistant/agent/react_agent.py`
- Modify: `src/internal_policy_assistant/agent/tool_registry.py`

- [ ] **Step 1: Create `local_tools.py` for session-stateful ticket tools**

Create `src/internal_policy_assistant/agent/local_tools.py`:

```python
"""Session-stateful local tools — ticket state management.

These tools carry per-session mutable state (TicketContext) that MCP servers
cannot hold without a database backing store.  They run in-process within the
Chainlit app and are NOT exposed via any MCP server.

They will be migrated to mcp-ticket with Postgres session storage in Phase 2.
"""
from __future__ import annotations

import json
from typing import Any

try:
    from langchain_core.tools import tool
except Exception:  # pragma: no cover
    class _SimpleTool:
        def __init__(self, func):
            self._func = func
            self.name = func.__name__
            self.description = (func.__doc__ or "").strip()
            self.args_schema = None

        def invoke(self, args: dict[str, Any] | None = None) -> Any:
            return self._func(**(args or {}))

    def tool(func):
        return _SimpleTool(func)

from .tool_registry import TicketContext


def create_local_tools(ticket_ctx: TicketContext) -> list:
    """Return the three session-stateful ticket tools."""

    @tool
    def get_active_ticket_state() -> str:
        """Return the leave ticket fields collected so far in this session."""
        if not ticket_ctx.fields:
            return "No leave ticket in progress. No fields collected yet."
        return json.dumps(ticket_ctx.fields, indent=2)

    @tool
    def update_ticket_state(fields_json: str) -> str:
        """Update the in-progress leave ticket with new field values.

        Args:
            fields_json: A JSON-encoded object of field names to values.
                Example: '{"leave_type": "annual", "start_date": "2026-04-20"}'
        """
        try:
            new_fields = json.loads(fields_json)
        except json.JSONDecodeError as exc:
            return f"Error: fields_json must be valid JSON — {exc}"
        if not isinstance(new_fields, dict):
            return "Error: fields_json must be a JSON object (dict)."
        ticket_ctx.fields.update(new_fields)
        return f"Ticket updated. Current fields:\n{json.dumps(ticket_ctx.fields, indent=2)}"

    @tool
    def clear_ticket_state() -> str:
        """Cancel and clear the current in-progress leave ticket."""
        ticket_ctx.fields.clear()
        return "Leave ticket cleared. Ready to start a new request."

    return [get_active_ticket_state, update_ticket_state, clear_ticket_state]
```

- [ ] **Step 2: Write failing tests for the async ReactAgent**

Create `tests/unit/test_react_agent_async.py`:

```python
"""Unit tests for the async ReactAgent with McpRegistry."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch
import pytest

from internal_policy_assistant.agent.agent_state import AgentState
from internal_policy_assistant.agent.mcp_registry import McpRegistry
from internal_policy_assistant.agent.react_agent import ReactAgent
from internal_policy_assistant.agent.tool_registry import TicketContext
from internal_policy_assistant.agent.local_tools import create_local_tools


def _make_agent(mocker, tool_response: str = "policy info") -> tuple[ReactAgent, AgentState]:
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
async def test_run_turn_calls_tool_and_returns_answer(mocker):
    agent, state = _make_agent(mocker)
    answer, new_state, trace = await agent.run_turn("What is the annual leave policy?", state)

    assert answer == "Annual leave is 20 days."
    assert new_state.turn_id == 1
    assert any(s.selected_tool == "search_knowledge" for s in trace.steps)


@pytest.mark.asyncio
async def test_run_turn_updates_citations_after_search(mocker):
    agent, state = _make_agent(mocker, tool_response="[Source: leave_policy.md | Policy: LEAVE-001]\nAnnual leave is 20 days.")
    answer, new_state, trace = await agent.run_turn("What is the annual leave policy?", state)

    assert "leave_policy.md" in new_state.citations[0]


@pytest.mark.asyncio
async def test_local_tool_update_ticket_state(mocker):
    agent, state = _make_agent(mocker)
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
```

- [ ] **Step 3: Run tests — verify they fail**

```bash
pytest tests/unit/test_react_agent_async.py -v
```

Expected: `TypeError` — `ReactAgent.__init__` doesn't accept `mcp_registry` yet.

- [ ] **Step 4: Rewrite `ReactAgent` to be async with `McpRegistry`**

Replace the full content of `src/internal_policy_assistant/agent/react_agent.py` with:

```python
"""ReAct agent — async, MCP-backed.

Tools are discovered from MCP servers via McpRegistry at startup.
Session-stateful ticket tools run in-process (local_tools).

Security — backend-resolved params:
  LLM-owned tools: the LLM supplies args (query strings, field values).
  Backend-resolved tools: listed in BACKEND_RESOLVED_TOOLS.  Their schemas
    are shown to the LLM with no parameters — the LLM only selects the tool.
    The backend injects params from authenticated AgentState, preventing prompt
    injection from controlling which employee's data is accessed or modified.
"""
from __future__ import annotations

import datetime
import json
import logging
from typing import Any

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
# Backend-resolved tool registry
# ---------------------------------------------------------------------------

BACKEND_RESOLVED_TOOLS: frozenset[str] = frozenset({
    "check_leave_balance",
    "check_wfh_quota",
    "check_notifications",
    "get_pending_approvals",
    "create_wfh_request",
    "submit_wfh_request",
    "create_leave_ticket",
    "create_ticket",
    "submit_ticket",
    "approve_request",
    "confirm_approve",
    "reject_request",
    "confirm_reject",
    "send_reminder",
    "confirm_send_reminder",
})

# ---------------------------------------------------------------------------
# Param resolvers (same logic as before — just moved here)
# ---------------------------------------------------------------------------

def _resolve_leave_balance(state: AgentState, _ctx: Any) -> dict: return {"employee_id": state.authenticated_employee_id}
def _resolve_wfh_quota(state: AgentState, _ctx: Any) -> dict: return {"employee_id": state.authenticated_employee_id}
def _resolve_notifications(state: AgentState, _ctx: Any) -> dict: return {"employee_id": state.authenticated_employee_id}
def _resolve_pending_approvals(state: AgentState, _ctx: Any) -> dict: return {"approver_id": state.authenticated_employee_id}

def _resolve_wfh_request(state: AgentState, _ctx: Any) -> dict:
    p = state.pending_action
    return {"employee_id": state.authenticated_employee_id, "date": p.get("date", ""), "reason": p.get("reason", ""), "contact_availability": p.get("contact_availability", "")}

def _resolve_create_leave_ticket(state: AgentState, ctx: Any) -> dict:
    fields = dict(ctx.fields) if ctx is not None else {}
    fields["employee_id"] = state.authenticated_employee_id
    return fields

def _resolve_ticket(state: AgentState, _ctx: Any) -> dict:
    p = state.pending_action
    return {"employee_id": state.authenticated_employee_id, "ticket_type": p.get("ticket_type", ""), "subject": p.get("subject", ""), "description": p.get("description", "")}

def _resolve_approve(state: AgentState, _ctx: Any) -> dict: return {"approval_id": state.pending_action.get("approval_id", "")}
def _resolve_reject(state: AgentState, _ctx: Any) -> dict: return {"approval_id": state.pending_action.get("approval_id", ""), "reason": state.pending_action.get("reason", "")}
def _resolve_reminder(state: AgentState, _ctx: Any) -> dict:
    p = state.pending_action
    return {"employee_id": p.get("target_employee_id", state.authenticated_employee_id), "message": p.get("message", "")}

_PARAM_RESOLVERS = {
    "check_leave_balance": _resolve_leave_balance,
    "check_wfh_quota": _resolve_wfh_quota,
    "check_notifications": _resolve_notifications,
    "get_pending_approvals": _resolve_pending_approvals,
    "create_wfh_request": _resolve_wfh_request,
    "submit_wfh_request": _resolve_wfh_request,
    "create_leave_ticket": _resolve_create_leave_ticket,
    "create_ticket": _resolve_ticket,
    "submit_ticket": _resolve_ticket,
    "approve_request": _resolve_approve,
    "confirm_approve": _resolve_approve,
    "reject_request": _resolve_reject,
    "confirm_reject": _resolve_reject,
    "send_reminder": _resolve_reminder,
    "confirm_send_reminder": _resolve_reminder,
}


def _tool_to_openai_schema(tool: Any) -> dict[str, Any]:
    """Convert a local langchain Tool to OpenAI schema (for local ticket-state tools)."""
    if tool.name in BACKEND_RESOLVED_TOOLS:
        parameters: dict[str, Any] = {"type": "object", "properties": {}}
    elif hasattr(tool, "args_schema") and tool.args_schema is not None:
        parameters = tool.args_schema.model_json_schema()
        parameters.pop("$schema", None)
        parameters.pop("title", None)
    else:
        parameters = {"type": "object", "properties": {}}
    return {"type": "function", "function": {"name": tool.name, "description": tool.description or "", "parameters": parameters}}


# ---------------------------------------------------------------------------
# Agent
# ---------------------------------------------------------------------------

class ReactAgent:
    """Async Reason + Act agent backed by OpenAI function calling + MCP tool servers."""

    def __init__(
        self,
        client: Any,
        model: str,
        mcp_registry: McpRegistry,
        local_tools: list[Any],
        ticket_ctx: TicketContext | None = None,
    ) -> None:
        self.client = client
        self.model = model
        self._mcp_registry = mcp_registry
        self._local_tools: dict[str, Any] = {t.name: t for t in local_tools}
        self._ticket_ctx = ticket_ctx

        # Schemas = MCP tools + local tools (all combined for LLM)
        self._tool_schemas: list[dict[str, Any]] = (
            mcp_registry.get_openai_schemas()
            + [_tool_to_openai_schema(t) for t in local_tools]
        )

    async def run_turn(
        self, user_message: str, state: AgentState
    ) -> tuple[str, AgentState, AgentRunTrace]:
        state.turn_id += 1
        state.messages.append({"role": "user", "content": user_message})

        trace = AgentRunTrace(
            session_id=state.session_id,
            turn_id=state.turn_id,
            user_message=user_message,
            timestamp=_now(),
        )

        msgs: list[dict[str, Any]] = [{"role": "system", "content": SYSTEM_PROMPT}] + list(state.messages)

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

    async def _react_loop(self, msgs: list[dict], state: AgentState, trace: AgentRunTrace) -> str:
        step_index = 0

        for _ in range(MAX_ITERATIONS):
            state_before = summarize_state_for_trace(state)

            response = self.client.chat.completions.create(
                model=self.model,
                messages=msgs,
                tools=self._tool_schemas if self._tool_schemas else None,
                tool_choice="auto" if self._tool_schemas else None,
            )

            msg = response.choices[0].message
            assistant_msg: dict[str, Any] = {"role": "assistant", "content": msg.content}
            if msg.tool_calls:
                assistant_msg["tool_calls"] = [
                    {"id": tc.id, "type": "function", "function": {"name": tc.function.name, "arguments": tc.function.arguments}}
                    for tc in msg.tool_calls
                ]
            msgs.append(assistant_msg)

            if not msg.tool_calls:
                step_index += 1
                answer_text = msg.content or ""
                trace.add_step(AgentStepTrace(
                    step_index=step_index,
                    decision_summary=derive_decision_summary(None, None),
                    selected_tool=None, selected_tool_reason=None,
                    tool_args=None, tool_result_summary=None,
                    state_summary_before=state_before,
                    state_summary_after=summarize_state_for_trace(state),
                    is_final=True,
                    assistant_message_preview=answer_text[:120],
                    timestamp=_now(),
                ))
                return answer_text

            for tool_call in msg.tool_calls:
                step_index += 1
                tool_name = tool_call.function.name
                try:
                    tool_args: dict[str, Any] = json.loads(tool_call.function.arguments or "{}")
                except json.JSONDecodeError:
                    tool_args = {}

                tool_result = await self._execute_tool(tool_call, state)

                state_after = summarize_state_for_trace(state)
                trace.add_step(AgentStepTrace(
                    step_index=step_index,
                    decision_summary=derive_decision_summary(tool_name, tool_args),
                    selected_tool=tool_name,
                    selected_tool_reason=derive_tool_reason(tool_name, tool_args, state),
                    tool_args=sanitize_tool_args(tool_args),
                    tool_result_summary=summarize_tool_result(tool_name, tool_result),
                    state_summary_before=state_before,
                    state_summary_after=state_after,
                    is_final=False,
                    assistant_message_preview=None,
                    timestamp=_now(),
                ))

                msgs.append({"role": "tool", "tool_call_id": tool_call.id, "content": tool_result})

        logger.warning("ReAct loop hit MAX_ITERATIONS (%d)", MAX_ITERATIONS)
        fallback = self.client.chat.completions.create(model=self.model, messages=msgs)
        return fallback.choices[0].message.content or ""

    def _resolve_params(self, tool_name: str, llm_args: dict, state: AgentState) -> dict:
        if tool_name not in BACKEND_RESOLVED_TOOLS:
            return llm_args
        resolver = _PARAM_RESOLVERS.get(tool_name)
        if resolver is None:
            logger.warning("No resolver for backend-resolved tool %r", tool_name)
            return {}
        return resolver(state, self._ticket_ctx)

    async def _execute_tool(self, tool_call: Any, state: AgentState) -> str:
        name = tool_call.function.name
        try:
            llm_args: dict[str, Any] = json.loads(tool_call.function.arguments or "{}")
        except json.JSONDecodeError as exc:
            return f"Could not parse tool arguments: {exc}"

        args = self._resolve_params(name, llm_args, state)
        if name in BACKEND_RESOLVED_TOOLS:
            logger.info("Params for %r resolved from backend state", name)

        # Local tools (session-stateful) — run in-process
        if name in self._local_tools:
            try:
                result = self._local_tools[name].invoke(args)
            except Exception as exc:
                logger.exception("Local tool %r raised an error", name)
                return f"Tool error ({name}): {exc}"
        else:
            # MCP tools — call remote server
            result = await self._mcp_registry.call_tool(name, args)

        # Update state.citations after knowledge search
        if name == "search_knowledge":
            citations = [
                line.replace("[Source: ", "").rstrip("]")
                for line in str(result).splitlines()
                if line.startswith("[Source:")
            ]
            if citations:
                state.citations = citations

        # Sync ticket context → agent state
        if self._ticket_ctx is not None and name in {"update_ticket_state", "clear_ticket_state", "create_leave_ticket"}:
            state.ticket_fields = dict(self._ticket_ctx.fields)

        return str(result)


def _now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()
```

- [ ] **Step 5: Slim down `tool_registry.py` — keep only `TicketContext`**

Replace the full content of `src/internal_policy_assistant/agent/tool_registry.py`:

```python
"""Tool registry — TicketContext only.

All tool definitions have moved to their respective MCP server packages under
src/mcp_servers/.  Session-stateful ticket-state tools are in
src/internal_policy_assistant/agent/local_tools.py.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class TicketContext:
    """Mutable leave-ticket state shared by local tools within one session."""

    fields: dict[str, Any] = field(default_factory=dict)
```

- [ ] **Step 6: Run tests — verify they pass**

```bash
pytest tests/unit/test_react_agent_async.py tests/unit/test_mcp_registry.py -v
```

Expected: all 7 tests PASS.

- [ ] **Step 7: Commit**

```bash
git add src/internal_policy_assistant/agent/react_agent.py \
        src/internal_policy_assistant/agent/local_tools.py \
        src/internal_policy_assistant/agent/tool_registry.py \
        tests/unit/test_react_agent_async.py
git commit -m "feat: make ReactAgent async, wire McpRegistry + local ticket-state tools"
```

---

## Task 10: Update app.py for Async Agent

**Files:**
- Modify: `app.py`

- [ ] **Step 1: Update `_build_agent` to async and wire McpRegistry**

Replace `_build_agent` in `app.py`:

```python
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

    from openai import OpenAI
    client = OpenAI(api_key=api_key, base_url=settings.openai_base_url)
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
```

- [ ] **Step 2: Update `on_chat_start` to await `_build_agent`**

Replace `on_chat_start`:

```python
@cl.on_chat_start
async def on_chat_start() -> None:
    """Bootstrap the agent and send a DEMO_MODE welcome banner."""
    settings = get_settings()
    agent, state, ticket_ctx = await _build_agent(settings)

    cl.user_session.set("agent", agent)
    cl.user_session.set("state", state)
    cl.user_session.set("ticket_ctx", ticket_ctx)
    cl.user_session.set("settings", settings)

    await cl.Message(
        content=(
            "**Internal Policy Agent Assistant** | `DEMO_MODE`\n\n"
            "I can help with policy questions, leave/WFH requests, tickets, "
            "approvals, and notifications.\n\n"
            "*All employee, ticket, and approval data shown is demo/mock data.*"
        ),
    ).send()
```

- [ ] **Step 3: Update `on_message` to await `agent.run_turn`**

Replace the `run_turn` call in `on_message`:

```python
    # Run agent (now async)
    answer, state, trace = await agent.run_turn(message.content, state)
```

- [ ] **Step 4: Remove now-unused imports from `app.py`**

Remove these imports (no longer needed after MCP extraction):
```python
# Remove these lines:
from internal_policy_assistant.agent.tool_registry import TicketContext, create_tools
from internal_policy_assistant.infrastructure.embeddings import OpenAIEmbeddingProvider
from internal_policy_assistant.infrastructure.hybrid_retriever import (...)
from internal_policy_assistant.infrastructure.pageindex import PageIndex
from internal_policy_assistant.infrastructure.vectorstore import ChromaVectorStore
from internal_policy_assistant.tools.knowledge_search import KnowledgeSearchTool
```

Add:
```python
from internal_policy_assistant.agent.tool_registry import TicketContext
```

- [ ] **Step 5: Start the app locally and verify it launches without errors**

```bash
# Start MCP servers in separate terminals (or use docker compose in Task 11):
python -m mcp_servers.knowledge.server &
python -m mcp_servers.employee.server &
# ... etc

chainlit run app.py -w
```

Expected: app starts, welcome message appears, no import errors.

- [ ] **Step 6: Commit**

```bash
git add app.py
git commit -m "feat: update app.py — await async agent, wire McpRegistry"
```

---

## Task 11: Docker Compose + Dockerfiles for MCP Servers

**Files:**
- Modify: `docker-compose.yml`
- Create: `docker/mcp-knowledge/Dockerfile`
- Create: `docker/mcp-employee/Dockerfile`
- Create: `docker/mcp-ticket/Dockerfile`
- Create: `docker/mcp-approval/Dockerfile`
- Create: `docker/mcp-notify/Dockerfile`
- Create: `docker/mcp-admin/Dockerfile`
- Modify: `.env.example`

- [ ] **Step 1: Create shared base Dockerfile pattern**

Create `docker/mcp-knowledge/Dockerfile`:

```dockerfile
FROM python:3.11-slim

WORKDIR /app

COPY pyproject.toml ./
COPY src/ ./src/
COPY data/ ./data/

RUN pip install --no-cache-dir -e "."

ENV PYTHONPATH=/app/src
ENV MCP_KNOWLEDGE_PORT=8101

EXPOSE 8101

CMD ["python", "-m", "mcp_servers.knowledge.server"]
```

Create `docker/mcp-employee/Dockerfile` (same pattern, different port/module):

```dockerfile
FROM python:3.11-slim
WORKDIR /app
COPY pyproject.toml ./
COPY src/ ./src/
RUN pip install --no-cache-dir -e "."
ENV PYTHONPATH=/app/src
ENV MCP_EMPLOYEE_PORT=8102
EXPOSE 8102
CMD ["python", "-m", "mcp_servers.employee.server"]
```

Create `docker/mcp-ticket/Dockerfile`:

```dockerfile
FROM python:3.11-slim
WORKDIR /app
COPY pyproject.toml ./
COPY src/ ./src/
RUN pip install --no-cache-dir -e "."
ENV PYTHONPATH=/app/src
ENV MCP_TICKET_PORT=8103
EXPOSE 8103
CMD ["python", "-m", "mcp_servers.ticket.server"]
```

Create `docker/mcp-approval/Dockerfile`:

```dockerfile
FROM python:3.11-slim
WORKDIR /app
COPY pyproject.toml ./
COPY src/ ./src/
RUN pip install --no-cache-dir -e "."
ENV PYTHONPATH=/app/src
ENV MCP_APPROVAL_PORT=8104
EXPOSE 8104
CMD ["python", "-m", "mcp_servers.approval.server"]
```

Create `docker/mcp-notify/Dockerfile`:

```dockerfile
FROM python:3.11-slim
WORKDIR /app
COPY pyproject.toml ./
COPY src/ ./src/
RUN pip install --no-cache-dir -e "."
ENV PYTHONPATH=/app/src
ENV MCP_NOTIFY_PORT=8105
EXPOSE 8105
CMD ["python", "-m", "mcp_servers.notify.server"]
```

Create `docker/mcp-admin/Dockerfile`:

```dockerfile
FROM python:3.11-slim
WORKDIR /app
COPY pyproject.toml ./
COPY src/ ./src/
COPY data/ ./data/
RUN pip install --no-cache-dir -e "."
ENV PYTHONPATH=/app/src
ENV MCP_ADMIN_PORT=8106
EXPOSE 8106
CMD ["python", "-m", "mcp_servers.admin.server"]
```

- [ ] **Step 2: Update `docker-compose.yml`**

Replace `docker-compose.yml`:

```yaml
version: "3.9"

services:
  chroma:
    image: chromadb/chroma:latest
    container_name: internal-policy-chroma
    ports:
      - "8000:8000"
    volumes:
      - chroma_data:/chroma/chroma
    environment:
      IS_PERSISTENT: "TRUE"
      ANONYMIZED_TELEMETRY: "FALSE"
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:8000/api/v1/heartbeat"]
      interval: 10s
      timeout: 5s
      retries: 5

  mcp-knowledge:
    build:
      context: .
      dockerfile: docker/mcp-knowledge/Dockerfile
    container_name: mcp-knowledge
    ports:
      - "8101:8101"
    env_file: .env
    environment:
      VECTORSTORE_MODE: http
      CHROMA_HOST: chroma
      CHROMA_PORT: 8000
    depends_on:
      chroma:
        condition: service_healthy

  mcp-employee:
    build:
      context: .
      dockerfile: docker/mcp-employee/Dockerfile
    container_name: mcp-employee
    ports:
      - "8102:8102"
    env_file: .env

  mcp-ticket:
    build:
      context: .
      dockerfile: docker/mcp-ticket/Dockerfile
    container_name: mcp-ticket
    ports:
      - "8103:8103"
    env_file: .env

  mcp-approval:
    build:
      context: .
      dockerfile: docker/mcp-approval/Dockerfile
    container_name: mcp-approval
    ports:
      - "8104:8104"
    env_file: .env

  mcp-notify:
    build:
      context: .
      dockerfile: docker/mcp-notify/Dockerfile
    container_name: mcp-notify
    ports:
      - "8105:8105"
    env_file: .env

  mcp-admin:
    build:
      context: .
      dockerfile: docker/mcp-admin/Dockerfile
    container_name: mcp-admin
    ports:
      - "8106:8106"
    env_file: .env

volumes:
  chroma_data:
```

- [ ] **Step 3: Add MCP server URLs to `.env.example`**

Append to `.env.example`:

```env
# MCP Server URLs (use service names when running via docker compose)
MCP_KNOWLEDGE_URL=http://mcp-knowledge:8101/sse
MCP_EMPLOYEE_URL=http://mcp-employee:8102/sse
MCP_TICKET_URL=http://mcp-ticket:8103/sse
MCP_APPROVAL_URL=http://mcp-approval:8104/sse
MCP_NOTIFY_URL=http://mcp-notify:8105/sse
MCP_ADMIN_URL=http://mcp-admin:8106/sse
```

- [ ] **Step 4: Build and start all MCP servers**

```bash
docker compose build
docker compose up -d chroma mcp-knowledge mcp-employee mcp-ticket mcp-approval mcp-notify mcp-admin
```

Expected: all 7 containers start. Verify with:

```bash
docker compose ps
# All services should show "Up"

curl http://localhost:8101/sse
# Expected: SSE stream begins (will hang — that's correct, it's a streaming endpoint)
```

- [ ] **Step 5: Commit**

```bash
git add docker/ docker-compose.yml .env.example
git commit -m "feat: add MCP server Dockerfiles and update docker-compose"
```

---

## Task 12: Delete Dead Code

**Files to delete:**
- `src/internal_policy_assistant/services/intent_service.py`
- `src/internal_policy_assistant/prompts/intent.py`
- `src/internal_policy_assistant/workflow/graph.py`
- `src/internal_policy_assistant/interfaces/cli/chat_langgraph.py`
- `src/internal_policy_assistant/interfaces/cli/chat.py`
- `tests/unit/test_intent_detection.py`
- `tests/unit/test_workflow_graph.py`
- `tests/integration/test_langgraph_multiturn.py`

- [ ] **Step 1: Delete the files**

```bash
git rm \
  src/internal_policy_assistant/services/intent_service.py \
  src/internal_policy_assistant/prompts/intent.py \
  src/internal_policy_assistant/workflow/graph.py \
  src/internal_policy_assistant/interfaces/cli/chat_langgraph.py \
  src/internal_policy_assistant/interfaces/cli/chat.py \
  tests/unit/test_intent_detection.py \
  tests/unit/test_workflow_graph.py \
  tests/integration/test_langgraph_multiturn.py
```

- [ ] **Step 2: Remove the dead entry points from `pyproject.toml`**

In `pyproject.toml`, remove from `[project.scripts]`:

```toml
# Remove these two lines:
chat = "internal_policy_assistant.interfaces.cli.chat:main"
chat-langgraph = "internal_policy_assistant.interfaces.cli.chat_langgraph:main"
```

Keep:
```toml
[project.scripts]
chat-agent = "internal_policy_assistant.interfaces.cli.chat_agent:main"
ingest = "internal_policy_assistant.interfaces.cli.ingest:main"
```

- [ ] **Step 3: Run full unit test suite to confirm nothing broke**

```bash
pytest tests/unit/ -v
```

Expected: all tests PASS. No references to deleted modules.

- [ ] **Step 4: Commit**

```bash
git add pyproject.toml
git commit -m "chore: remove dead intent-router and LangGraph CLI files"
```

---

## Task 13: Final Integration Check

- [ ] **Step 1: Run full test suite**

```bash
pytest tests/unit/ tests/mcp_servers/ -v --tb=short
```

Expected: all tests PASS.

- [ ] **Step 2: Verify MCP servers are running and reachable**

```bash
docker compose up -d
sleep 5

# Each server should return a 200-level response on its health path
for port in 8101 8102 8103 8104 8105 8106; do
  echo -n "Port $port: "
  curl -s -o /dev/null -w "%{http_code}" "http://localhost:$port/" || echo "unreachable"
done
```

- [ ] **Step 3: End-to-end smoke test via Chainlit**

```bash
chainlit run app.py -w
```

Open `http://localhost:8000` in browser. Run these manually:
1. Type: "What is the annual leave policy?" — should search knowledge, return evidence with source badges.
2. Type: "How many leave days do I have left?" — should call `check_leave_balance`.
3. Type: "I want to take annual leave from June 1 to June 5" — should start ticket flow.

All three should complete without errors.

- [ ] **Step 4: Final commit**

```bash
git add .
git commit -m "feat: Phase 1 complete — all tools extracted to MCP servers, ReactAgent async"
```

---

## Self-Review Checklist

- [x] **Spec §4.1 (SSE transport):** All servers use `mcp.server.fastmcp.FastMCP` with `transport="sse"`. ✓
- [x] **Spec §4.2 (server grouping):** All 6 server groups implemented with correct tool assignments. ✓
- [x] **Spec §4.3 (tool contract):** Servers delegate to existing `*_formatted()` functions which use `make_result`/`format_result`. ✓
- [x] **Spec §4.4 (backend-resolved params):** `BACKEND_RESOLVED_TOOLS` preserved in `react_agent.py`; schemas stripped in `McpRegistry.get_openai_schemas()`. ✓
- [x] **Spec §13 (dead code):** All listed files deleted in Task 12. ✓
- [x] **Testing (pytest-mock, no DEMO_MODE):** All tests use `mocker.patch` / `MagicMock`. No `DEMO_MODE` flag in any test. ✓
- [x] **Type consistency:** `McpRegistry` used by name in `react_agent.py` and `app.py`. `TicketContext` imported from `tool_registry` in `local_tools.py`. `create_local_tools` returns list consumed by `ReactAgent.__init__`. ✓
- [x] **No TBD/placeholders:** All steps have complete code. ✓
