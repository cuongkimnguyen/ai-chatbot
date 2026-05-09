# Project: Internal Policy Agent Assistant

An async Reason + Act agent for internal HR/IT policy Q&A and employee self-service.

---

# Architecture

**Entry point:** `chainlit run app.py -w`

**Agent:** `src/internal_policy_assistant/agent/react_agent.py`
- Async `ReactAgent` using OpenAI function calling (`AsyncOpenAI`)
- Tools discovered from 6 MCP servers at startup via `McpRegistry`
- Session-stateful ticket tools run in-process (`local_tools.py`)
- `BACKEND_RESOLVED_TOOLS` in `agent_constants.py` — params stripped from LLM schemas, injected from `AgentState`

**MCP servers** (`src/mcp_servers/`): `knowledge`, `employee`, `ticket`, `approval`, `notify`, `admin`
- Each is an independent FastMCP service (SSE transport)
- Started via `docker compose up`
- Ports: 8101–8106

**RAG:** Hybrid PageIndex + ChromaDB via `src/internal_policy_assistant/infrastructure/`

**UI:** Chainlit (`app.py`) — grouped answer/evidence/tool-status display

---

# Capabilities

1. Policy knowledge Q&A with evidence citations
2. Leave/WFH request creation with confirmation
3. Ticket creation and status
4. Approval workflow
5. Notifications and reminders
6. Admin policy listing
7. Multi-turn conversation with ticket slot-filling

---

# Rules

- `BACKEND_RESOLVED_TOOLS`: LLM only selects tool; backend injects employee/approval IDs from authenticated session
- Confirmation required before all write actions
- All tool results follow `{success, data, message, trace_id, requires_confirmation, demo_mode}` contract
- Policy answers must cite source metadata (title, section, path)
- DEMO_MODE mock data used until real APIs are wired (Phase 2)

---

# Development

```bash
# Start MCP servers + Chroma
docker compose up -d

# Run Chainlit UI
chainlit run app.py -w

# Run tests
pytest tests/unit/ tests/mcp_servers/ -v

# Ingest policy documents
ingest
```

---

# Code Layout

```
app.py                        Chainlit entrypoint
src/
  mcp_servers/                6 FastMCP tool servers
  internal_policy_assistant/
    agent/                    ReactAgent, McpRegistry, local_tools, agent_constants
    infrastructure/           Embeddings, ChromaDB, PageIndex, HybridRetriever
    tools/                    Tool implementations (used by MCP servers)
    config.py                 Settings (env vars)
    observability/            Conversation logger, trace
tests/
  unit/                       Agent + tool unit tests
  mcp_servers/                MCP server integration tests
docker/                       Dockerfiles per MCP server
```
