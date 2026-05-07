# Production Migration Design
**Project:** Internal Policy Agent Assistant  
**Date:** 2026-05-07  
**Status:** Approved  
**Author:** cuongkimnguyen

---

## 1. Goal

Migrate the Internal Policy Agent Assistant from a hackathon demo to a production-ready internal tool serving ~5,000 employees on a single cloud VM (EC2 or equivalent). The core agent architecture (ReAct + OpenAI function calling, hybrid RAG) is sound and stays intact. This migration adds: authentication, real data connectors via MCP servers, conversation persistence, structured observability with token tracking, and a CI/CD pipeline.

---

## 2. Scope

**In scope:**
- Separate all tools into independently deployable MCP servers
- Add Okta SSO authentication via `oauth2-proxy` at the Nginx layer
- Replace mock (`DemoRepository`) connectors with real HTTP clients to internal org APIs
- Add PostgreSQL for conversation history
- Replace scattered `logging` calls with `structlog` → Loki → Grafana (with token usage per turn)
- Containerize all services in a production Docker Compose
- Add GitHub Actions CI/CD pipeline
- Replace `DEMO_MODE`-based test isolation with proper `pytest-mock` mocking

**Out of scope:**
- Kubernetes / container orchestration (single VM is sufficient for 5,000 users)
- Multi-tenant support
- Mobile or Slack interface (future)
- Rewriting the ReAct agent loop or LangGraph migration

---

## 3. Architecture Overview

```
Browser
  │
  ▼
Nginx (reverse proxy)
  │
oauth2-proxy (Okta OIDC) ──── Okta tenant
  │
  ▼
Chainlit App :8080
  │  (reads X-Auth-User, X-Auth-Email headers)
  │
  ├── ReactAgent
  │     ├── MCP Client ──────────────────────────┐
  │     └── AgentState (PostgreSQL-backed)        │
  │                                               │
  ▼                                               ▼
PostgreSQL :5432                    MCP Servers (SSE transport)
ChromaDB   :8000                      mcp-knowledge  :8101
                                       mcp-employee   :8102
                                       mcp-ticket     :8103
                                       mcp-approval   :8104
                                       mcp-notify     :8105
                                       mcp-admin      :8106
                                         │
                                         ▼
                                    Internal Org APIs
                                    (Employee DB, Ticket, Approval, Notify)

Logging pipeline:
  All containers → stdout (JSON)
  Promtail → Loki :3100
  Grafana :3000 → dashboards + alerts
```

---

## 4. MCP Server Design

### 4.1 Transport

All MCP servers use **HTTP + SSE (Server-Sent Events)** transport via the `mcp` Python SDK (`FastMCP`). Each runs as a separate Docker Compose service. The Chainlit app connects as an MCP client at startup and discovers tools from all servers.

### 4.2 Server Grouping

| Server | Port | Tools | Backing Resource |
|--------|------|-------|------------------|
| `mcp-knowledge` | 8101 | `search_knowledge`, `compare_policies`, `list_policies` | ChromaDB + PageIndex |
| `mcp-employee` | 8102 | `check_leave_balance`, `check_wfh_quota` | Internal Employee API |
| `mcp-ticket` | 8103 | `create_ticket`, `submit_ticket`, `search_tickets`, `get_ticket_status`, ticket state ops | Internal Ticket API |
| `mcp-approval` | 8104 | `get_pending_approvals`, `approve_request`, `confirm_approve`, `reject_request`, `confirm_reject` | Internal Approval API |
| `mcp-notify` | 8105 | `check_notifications`, `send_reminder`, `confirm_send_reminder` | Internal Notify API |
| `mcp-admin` | 8106 | `list_policies` (admin operations) | Policy file store |

### 4.3 Tool Contract

All tools continue to return the existing contract:
```python
{
  "success": bool,
  "data": Any,
  "message": str,
  "trace_id": str,
  "requires_confirmation": bool,
  "demo_mode": bool  # always False in production
}
```

### 4.4 Security: Backend-Resolved Params

The existing backend-resolved params pattern is preserved. Write-action tools (`create_ticket`, `approve_request`, etc.) do **not** accept `employee_id` from LLM-generated arguments. The `employee_id` is always injected by the `ReactAgent` from `AgentState.authenticated_employee_id`, which is set from the Okta-authenticated session header.

### 4.5 Package Structure

```
src/
  mcp_servers/
    knowledge/
      __init__.py
      server.py       # FastMCP app, tool definitions
      retriever.py    # ChromaDB + PageIndex logic (moved from infrastructure/)
    employee/
      __init__.py
      server.py
      client.py       # HTTP client to internal Employee API
    ticket/
      __init__.py
      server.py
      client.py
    approval/
      __init__.py
      server.py
      client.py
    notify/
      __init__.py
      server.py
      client.py
    admin/
      __init__.py
      server.py
```

---

## 5. Authentication

### 5.1 Flow

```
1. User visits https://policy-assistant.internal.org
2. Nginx forwards to oauth2-proxy
3. oauth2-proxy redirects to Okta OIDC login
4. Okta authenticates and returns ID token
5. oauth2-proxy validates token, sets session cookie
6. Nginx injects headers: X-Auth-User, X-Auth-Email, X-Auth-Groups
7. Chainlit on_chat_start reads X-Auth-User → AgentState.authenticated_employee_id
```

### 5.2 Components

- **`oauth2-proxy`**: Docker container, configured with Okta OIDC provider URL, client ID/secret.
- **Nginx**: Reverse proxy, passes auth headers, handles TLS termination (Let's Encrypt or org cert).
- **Chainlit**: No auth code. Reads `X-Auth-User` header only. Falls back to `EMP-UNKNOWN` in local dev (DEMO_MODE).
- **MCP servers**: Trust `employee_id` passed via tool arguments from the agent. No direct Okta dependency.

### 5.3 Required Okta Config

```
Application type: Web (OIDC)
Grant type: Authorization Code
Redirect URI: https://policy-assistant.internal.org/oauth2/callback
Logout URI: https://policy-assistant.internal.org/oauth2/sign_out
Groups claim: include employee group memberships (for admin tool access control)
```

---

## 6. Data & Persistence

### 6.1 PostgreSQL Schema

```sql
-- Conversation sessions
CREATE TABLE conversations (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    employee_id VARCHAR(64) NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Individual turns
CREATE TABLE messages (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    conversation_id UUID NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    role            VARCHAR(16) NOT NULL,  -- 'user' | 'assistant' | 'tool'
    content         TEXT,
    tool_calls      JSONB,
    tokens_prompt   INT,
    tokens_completion INT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX messages_conversation_id_idx ON messages(conversation_id);
CREATE INDEX conversations_employee_id_idx ON conversations(employee_id);
```

### 6.2 Internal API Connectors

Each MCP server's `client.py` wraps the org's internal APIs with a thin `httpx.AsyncClient`. The interface mirrors the current `DemoRepository` contract so the tool logic requires no changes.

```python
class EmployeeApiClient:
    async def get_leave_balance(self, employee_id: str) -> dict: ...
    async def get_wfh_quota(self, employee_id: str) -> dict: ...
```

When `DEMO_MODE=true` (local dev / E2E smoke tests), the MCP server swaps in the existing `DemoRepository` implementation. The flag is read at server startup, not per-request.

### 6.3 ChromaDB

Unchanged. Persistent Docker volume. Ingest script (`ingest` CLI entry point) runs on first deploy and after policy updates.

---

## 7. Observability

### 7.1 Structured Logging

All services use `structlog` with JSON output to stdout. Promtail ships container logs to Loki.

**Agent turn log (one line per turn):**
```json
{
  "event": "agent_turn",
  "session_id": "uuid",
  "conversation_id": "uuid",
  "employee_id": "EMP-1234",
  "turn_id": 3,
  "tools_called": ["search_knowledge"],
  "latency_ms": 420,
  "model": "GPT-5-mini",
  "tokens": {
    "prompt": 1842,
    "completion": 312,
    "thinking": 890,
    "total": 3044
  },
  "token_timeline": [
    {"iteration": 1, "prompt": 924, "completion": 156, "thinking": 445, "timestamp": "2026-05-07T10:23:10.120Z"},
    {"iteration": 2, "prompt": 918, "completion": 156, "thinking": 445, "timestamp": "2026-05-07T10:23:10.890Z"}
  ],
  "error": null,
  "timestamp": "2026-05-07T10:23:11Z"
}
```

**Token field definitions:**
- `prompt`: input tokens sent to the model (system prompt + conversation history + tool schemas)
- `completion`: output tokens generated by the model (text + tool call JSON)
- `thinking`: reasoning/chain-of-thought tokens consumed internally by the model (available on models that support extended reasoning, e.g. o1, o3, Claude 3.7 Sonnet). Zero for models that do not expose thinking tokens.
- `total`: `prompt + completion + thinking`
- `token_timeline`: per-iteration breakdown — since a single agent turn may run multiple ReAct loop iterations, this lets you see exactly when tokens were consumed and how many per reasoning step.

Token counts are captured from `response.usage` in `ReactAgent._react_loop` at each iteration. `thinking` tokens are read from `response.usage.completion_tokens_details.reasoning_tokens` (OpenAI) or the model-equivalent field. Counts are accumulated across all iterations and logged once at turn end.

### 7.2 Metrics (Prometheus + Grafana)

| Metric | Labels | Description |
|--------|--------|-------------|
| `agent_turn_latency_ms` | `model` | End-to-end latency per turn |
| `agent_tool_calls_total` | `tool_name` | Tool call count per tool |
| `agent_tool_errors_total` | `tool_name` | Tool error count per tool |
| `agent_tokens_total` | `model`, `token_type` | Token count labelled by type: `prompt`, `completion`, `thinking`, `total` |
| `agent_thinking_tokens_total` | `model` | Reasoning/thinking tokens only — tracked separately for cost visibility |
| `agent_tokens_per_iteration` | `model`, `turn_id` | Token spend per ReAct loop iteration (time-series, shows when tokens are consumed) |
| `agent_sessions_active` | — | Active Chainlit sessions |
| `mcp_server_request_latency_ms` | `server` | Per MCP server request latency |

### 7.3 Dashboards

- **Agent Overview**: turns/min, avg latency, error rate, MAX_ITERATIONS hits
- **Token Usage — by type**: stacked time-series of prompt / completion / thinking tokens per hour, showing exactly *when* the model is doing heavy reasoning vs. generating output
- **Token Cost**: total tokens/day by type, per-user, per-tool; estimated cost with configurable rate per 1k tokens (separate rates for prompt, completion, thinking — thinking tokens are typically priced higher)
- **ReAct Iteration Depth**: histogram of iterations per turn — high iteration counts correlate with high thinking token usage
- **Tool Usage**: breakdown by tool, error rate per tool
- **MCP Server Health**: per-server request latency + availability

### 7.4 Alerts

| Alert | Condition |
|-------|-----------|
| Agent loop stuck | `MAX_ITERATIONS` hit rate > 5% over 5 min |
| MCP server down | Any MCP server unreachable for > 1 min |
| High token spend | Daily tokens > configurable threshold |
| ChromaDB down | Health check failing |
| Postgres down | Connection pool exhausted |

---

## 8. Agent Evaluation

### 8.1 Reasoning Step Logging

Every ReAct iteration is recorded as a structured reasoning step, written to Postgres alongside the conversation. This gives a full audit trail of how the agent arrived at each answer.

**Postgres schema addition:**
```sql
CREATE TABLE agent_reasoning_steps (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    conversation_id UUID NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    turn_id         INT NOT NULL,
    step_index      INT NOT NULL,           -- iteration within the turn
    step_type       VARCHAR(16) NOT NULL,   -- 'tool_call' | 'final_answer'
    tool_name       VARCHAR(64),            -- null for final_answer steps
    tool_args       JSONB,                  -- sanitized (no PII)
    tool_result     TEXT,                   -- truncated at 2000 chars
    decision_summary TEXT,                  -- human-readable reason derived from tool/args
    thinking_preview TEXT,                  -- first 500 chars of reasoning tokens (if exposed by model)
    tokens_prompt   INT,
    tokens_completion INT,
    tokens_thinking INT,
    latency_ms      INT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX reasoning_steps_conversation_turn_idx
    ON agent_reasoning_steps(conversation_id, turn_id);
```

**Step log (structlog, one line per iteration):**
```json
{
  "event": "reasoning_step",
  "conversation_id": "uuid",
  "turn_id": 3,
  "step_index": 1,
  "step_type": "tool_call",
  "tool_name": "search_knowledge",
  "tool_args": {"query": "annual leave entitlement"},
  "decision_summary": "Searching knowledge base for: annual leave entitlement",
  "thinking_preview": "The user is asking about leave policy. I should search the knowledge base first...",
  "tokens": {"prompt": 924, "completion": 88, "thinking": 312},
  "latency_ms": 210,
  "timestamp": "2026-05-07T10:23:10.120Z"
}
```

Reasoning steps are captured in `ReactAgent._react_loop` at each iteration using the existing `AgentStepTrace` model, extended with `thinking_preview` and per-step token counts.

### 8.2 DeepEval Setup

**DeepEval** is used for automated LLM evaluation. It runs in CI on a golden dataset and can be triggered on-demand against production traces.

**Installation:**
```
deepeval  (added to pyproject.toml [project.optional-dependencies] eval)
```

**Metrics configured:**

| Metric | What it measures | Threshold |
|--------|-----------------|-----------|
| `AnswerRelevancyMetric` | Final answer addresses the user's question | ≥ 0.8 |
| `FaithfulnessMetric` | Answer is grounded in retrieved evidence (no hallucination) | ≥ 0.85 |
| `ContextualRecallMetric` | Retrieved chunks contain the information needed to answer | ≥ 0.75 |
| `ToolCorrectnessMetric` | Agent selected the right tool(s) for the intent | ≥ 0.9 |
| `ReasoningStepCorrectnessMetric` | Each reasoning step logically follows from the previous | ≥ 0.8 |

**Golden dataset** (`tests/eval/golden_dataset.json`):
A curated set of ~50 test cases covering:
- Policy Q&A (RAG retrieval + answer faithfulness)
- Leave/WFH ticket creation (tool selection correctness)
- Multi-turn conversations (context retention)
- Edge cases (missing evidence, ambiguous intent)

Each case includes: `input`, `expected_output`, `expected_tools`, `context` (relevant policy chunks).

**Test file (`tests/eval/test_deepeval.py`):**
```python
from deepeval import evaluate
from deepeval.metrics import AnswerRelevancyMetric, FaithfulnessMetric, ToolCorrectnessMetric
from deepeval.test_case import LLMTestCase, LLMTestCaseParams

def test_policy_answer_quality(golden_case):
    test_case = LLMTestCase(
        input=golden_case["input"],
        actual_output=golden_case["actual_output"],   # from agent run
        expected_output=golden_case["expected_output"],
        retrieval_context=golden_case["context"],
        tools_called=golden_case["tools_called"],
    )
    evaluate([test_case], metrics=[
        AnswerRelevancyMetric(threshold=0.8),
        FaithfulnessMetric(threshold=0.85),
        ToolCorrectnessMetric(threshold=0.9),
    ])
```

### 8.3 Evaluation Runs

| When | What runs | How |
|------|-----------|-----|
| CI (on merge to main) | Full golden dataset eval | `pytest tests/eval/` in GitHub Actions eval job |
| Post-deploy | Smoke eval (10 critical cases) | Triggered automatically after deploy step |
| On-demand | Full eval against production traces | `deepeval run` CLI on collected prod logs |
| Weekly | Drift detection — compare eval scores over time | Scheduled GitHub Actions job |

**Eval results are stored in Postgres:**
```sql
CREATE TABLE eval_runs (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    run_type    VARCHAR(32),   -- 'ci' | 'post_deploy' | 'on_demand' | 'weekly'
    git_sha     VARCHAR(40),
    scores      JSONB,         -- {metric_name: score}
    passed      BOOLEAN,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
```

A **Grafana panel** on the Agent Overview dashboard shows eval score trends over time — a drop in `FaithfulnessMetric` signals RAG degradation; a drop in `ToolCorrectnessMetric` signals prompt regression.

---

## 9. CI/CD Pipeline

### 9.1 GitHub Actions

```yaml
# On every push to main / PR:
jobs:
  lint:        ruff check + mypy
  unit-tests:  pytest tests/unit/ (pytest-mock, no real services)
  integration: pytest tests/integration/ (testcontainers: Postgres + ChromaDB)
  eval:        pytest tests/eval/ (DeepEval golden dataset)

# On merge to main:
jobs:
  build:   docker build each service image, tag with git SHA
  push:    push to registry (GHCR or ECR)
  deploy:  SSH to EC2 → docker compose pull && docker compose up -d --no-deps <changed services>
  smoke-eval: run 10-case DeepEval smoke set against deployed stack
```

### 9.2 Deploy Strategy

Rolling restart per service (Docker Compose `--no-deps`). No downtime for stateless MCP servers. Chainlit app restarts last. Conversation state is persisted in Postgres, so in-flight sessions resume after restart.

---

## 10. Testing Strategy

| Layer | Tool | Approach |
|-------|------|----------|
| Unit | `pytest` + `pytest-mock` | Mock HTTP clients and DB at the boundary. No `DEMO_MODE` flag. |
| MCP server | `pytest` + `pytest-mock` | Mock internal API HTTP client; test tool logic in isolation. |
| Integration | `pytest` + `testcontainers` | Real Postgres + ChromaDB spun up per test session. |
| E2E / smoke | Docker Compose test stack | `DEMO_MODE=true` for stable predictable data across full stack. |
| CI gate | GitHub Actions | Unit + integration on every push; smoke on deploy. |

`DEMO_MODE=true` is **only** used in E2E smoke tests. Unit and integration tests use explicit mocks.

---

## 10. Docker Compose (Production)

```yaml
services:
  nginx:          reverse proxy + TLS
  oauth2-proxy:   Okta OIDC (port 4180)
  chainlit:       main app (port 8080)
  chroma:         vector store (port 8000)
  postgres:       conversation history (port 5432)
  mcp-knowledge:  (port 8101)
  mcp-employee:   (port 8102)
  mcp-ticket:     (port 8103)
  mcp-approval:   (port 8104)
  mcp-notify:     (port 8105)
  mcp-admin:      (port 8106)
  loki:           log aggregation (port 3100)
  promtail:       log shipper (sidecar)
  grafana:        dashboards (port 3000)
```

All services share a private Docker network. Only Nginx is exposed on the host (ports 80/443). Grafana is exposed on :3000 behind Nginx auth.

---

## 11. Secrets Management

All secrets are injected via `.env` file on the VM (never committed to git). GitHub Actions uses repository secrets for the deploy SSH key and registry credentials.

Required secrets:
```
OKTA_CLIENT_ID, OKTA_CLIENT_SECRET, OKTA_ISSUER_URL
OPENAI_API_KEY
POSTGRES_PASSWORD
INTERNAL_EMPLOYEE_API_KEY
INTERNAL_TICKET_API_KEY
INTERNAL_APPROVAL_API_KEY
INTERNAL_NOTIFY_API_KEY
COOKIE_SECRET  # oauth2-proxy session encryption
```

---

## 12. Migration Phases

### Phase 1 — MCP Server Extraction
Extract tools into 6 MCP servers. Wire MCP client into ReactAgent. Keep existing tool logic unchanged. All unit tests pass with `pytest-mock`.

### Phase 2 — Auth + Real Connectors
Add `oauth2-proxy` + Nginx. Wire Okta headers into `AgentState`. Replace `DemoRepository` with `HttpClient` in each MCP server. Add Postgres conversation persistence.

### Phase 3 — Observability
Replace `logging.basicConfig` with `structlog`. Add token usage tracking in `_react_loop`. Wire Loki + Grafana. Create dashboards and alerts.

### Phase 4 — Agent Evaluation
Extend `AgentStepTrace` with `thinking_preview` and per-step token counts. Add `agent_reasoning_steps` and `eval_runs` Postgres tables. Write DeepEval golden dataset (50 cases). Wire `pytest tests/eval/` into CI. Add eval score trend panel to Grafana.

### Phase 5 — CI/CD + Hardening
Add GitHub Actions pipeline (lint, unit, integration, eval, build, deploy, smoke-eval). Write integration tests with `testcontainers`. Final smoke test. Update README for production ops.

---

## 13. Files to Remove (Dead Code)

These files exist from earlier iterations and should be deleted during migration:

- `src/internal_policy_assistant/services/intent_service.py`
- `src/internal_policy_assistant/prompts/intent.py`
- `src/internal_policy_assistant/workflow/graph.py` (LangGraph experiment)
- `src/internal_policy_assistant/interfaces/cli/chat_langgraph.py`
- `src/internal_policy_assistant/interfaces/cli/chat.py` (old non-agent CLI)
- `tests/unit/test_intent_detection.py`
- `tests/unit/test_workflow_graph.py`
- `tests/integration/test_langgraph_multiturn.py`
