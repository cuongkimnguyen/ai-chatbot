# Architecture Handoff Document

## What Was Built

The Internal Policy Agent Assistant is a production-ready AI chatbot that:

- Answers employee HR/IT policy questions using hybrid RAG (PageIndex tree-search + vector search)
- Manages leave tickets, WFH requests, approvals, and notifications via 6 FastMCP tool servers
- Uses an async ReAct agent loop (Reason + Act) with OpenAI function calling
- Provides a Chainlit web UI with grouped evidence, tool status, and audio responses
- Implements BACKEND_RESOLVED_TOOLS security model to prevent prompt injection in write actions

## Current State (as of 2026-05-08)

### What Works (Phase 1 complete)

- AsyncOpenAI-backed `ReactAgent` with 10-iteration ReAct loop
- `McpRegistry` discovers and routes to all 6 MCP servers via SSE
- `AgentState` tracks authenticated employee, conversation history, ticket state, citations
- Full `AgentRunTrace` / `AgentStepTrace` observability per turn
- `TicketContext` session-stateful local tools (get/update/clear ticket state)
- BACKEND_RESOLVED_TOOLS: 14 tools with backend-injected params, LLM args discarded
- Docker Compose: ChromaDB + 6 MCP servers running together
- 247 tests passing; `asyncio_mode = auto`

### Known Gaps (blocking production)

1. **No Dockerfile for the Chainlit app** — must be created before deployment
2. **No `/health` endpoints on MCP servers** — ALB health checks will fail
3. **JSONL file logging** — must migrate to CloudWatch Logs stdout before multi-task ECS
4. **No auth layer in code** — ALB OIDC handles authn, but `authenticated_employee_id` must be extracted from the `x-amzn-oidc-data` header in `on_chat_start`
5. **ChromaDB as vector store** — must migrate to Amazon OpenSearch Serverless for production
6. **McpRegistry per session** — should become a singleton at ECS task startup for performance

## First Production Actions (in order)

1. Create `Dockerfile` for Chainlit app (multi-stage, optional TTS layer)
2. Add `/health` HTTP endpoint to all 6 FastMCP servers
3. Update `app.py` to extract `authenticated_employee_id` from ALB JWT header
4. Update `ConversationLogger` to write structured JSON to stdout
5. Update database connection strings to read from Secrets Manager
6. Run Terraform modules: VPC → data layer → compute → observability → CI/CD
7. Migrate policy documents from ChromaDB to OpenSearch Serverless
8. Run end-to-end staging test with Okta OIDC integration

## Architecture Documentation Index

All architecture documentation lives in this directory:

| File | Purpose |
|---|---|
| `README.md` | System summary, service list, open questions |
| `HANDOFF.md` | This document |
| `diagrams/01-12` | Complete set of architecture diagrams |
| `decisions/ADR-001-005` | Architecture decision records |
| `guardrails/NEVER_DO.md` | Hard prohibitions |
| `guardrails/ALWAYS_DO.md` | Required practices |
| `guardrails/DIRECTOR_ROLE.md` | Who reviews what |
| `guardrails/IMPLEMENTOR_ROLE.md` | Implementation boundaries |
| `guardrails/CODE_REVIEW_CHECKLIST.md` | PR checklist |
| `production-readiness/CHECKLIST.md` | Go-live checklist |
| `production-readiness/RISK_REGISTER.md` | Known risks with mitigations |
| `production-readiness/OPEN_QUESTIONS.md` | Unanswered decisions |
| `iac/TERRAFORM_PLAN.md` | Terraform module structure and order |
| `iac/CDK_PLAN.md` | CDK alternative |
| `iac/ENVIRONMENT_STRATEGY.md` | Dev/staging/prod differences |

## Key Files in the Codebase

| File | Purpose |
|---|---|
| `app.py` | Chainlit entry point |
| `src/internal_policy_assistant/agent/react_agent.py` | ReAct agent loop |
| `src/internal_policy_assistant/agent/mcp_registry.py` | MCP tool discovery + routing |
| `src/internal_policy_assistant/agent/agent_state.py` | Session state model |
| `src/internal_policy_assistant/agent/agent_constants.py` | BACKEND_RESOLVED_TOOLS definition |
| `src/internal_policy_assistant/agent/local_tools.py` | In-process ticket state tools |
| `src/internal_policy_assistant/agent/trace_models.py` | AgentRunTrace, AgentStepTrace |
| `docker-compose.yml` | Local dev: ChromaDB + 6 MCP servers |
| `pyproject.toml` | Python dependencies and tool config |
| `tests/` | 247 passing tests |

## Contact

For architecture questions, update the relevant ADR and add to `OPEN_QUESTIONS.md`. Do not make production architecture changes without a Director review.
