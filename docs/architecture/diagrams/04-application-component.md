# 04 — Application Component Diagram

## Purpose

Documents the internal module structure of the Chainlit app and each MCP server, their responsibilities, and the interfaces between them.

## Diagram

```mermaid
flowchart LR
    Browser["Browser\n(Chainlit UI)"]

    subgraph ChainlitApp["Chainlit App — app.py"]
        direction TB
        OnStart["on_chat_start\n_build_agent()"]
        OnMsg["on_message\nrun_turn()"]
        AgentLoop["ReactAgent\n_react_loop()"]
        McpReg["McpRegistry\n(tool discovery + routing)"]
        LocalTools["Local Tools\n(ticket state — in-process)"]
        State["AgentState\n(session memory)"]
        Trace["AgentRunTrace\n(step observability)"]
        TTS["TTSService\nfacebook/mms-tts-eng"]
        Logger["ConversationLogger\n→ CloudWatch Logs"]
    end

    subgraph MCP["MCP Tool Servers (SSE)"]
        MCPKnowledge["mcp-knowledge :8101\nsearch_knowledge\ningest_document"]
        MCPEmployee["mcp-employee :8102\ncheck_leave_balance\ncheck_wfh_quota\ncheck_notifications\nget_pending_approvals"]
        MCPTicket["mcp-ticket :8103\ncreate_leave_ticket\ncreate_ticket\nsubmit_ticket\ncreate_wfh_request\nsubmit_wfh_request"]
        MCPApproval["mcp-approval :8104\napprove_request\nconfirm_approve\nreject_request\nconfirm_reject"]
        MCPNotify["mcp-notify :8105\nsend_reminder\nconfirm_send_reminder"]
        MCPAdmin["mcp-admin :8106\nlist_policies\nupdate_policy_status\nrebuild_index"]
    end

    subgraph DataLayer["Data Layer"]
        OpenSearch["OpenSearch\nServerless"]
        Aurora["Aurora\nPostgreSQL"]
        S3["S3\npolicy-docs / tts-audio"]
        Redis["ElastiCache\nRedis"]
    end

    subgraph External["External Systems"]
        LLMGW["Custom OpenAI Gateway\ncompletions + embeddings"]
        HRIS["HRIS API"]
        TMS["TMS API"]
        AMS["AMS API"]
        NotifAPI["Notification API"]
    end

    Browser --> OnStart
    Browser --> OnMsg
    OnStart --> McpReg
    OnStart --> LocalTools
    OnMsg --> AgentLoop
    AgentLoop --> McpReg
    AgentLoop --> LocalTools
    AgentLoop --> State
    AgentLoop --> Trace
    AgentLoop --> LLMGW
    AgentLoop --> TTS
    TTS --> S3
    OnMsg --> Logger

    McpReg --> MCPKnowledge
    McpReg --> MCPEmployee
    McpReg --> MCPTicket
    McpReg --> MCPApproval
    McpReg --> MCPNotify
    McpReg --> MCPAdmin

    MCPKnowledge --> OpenSearch
    MCPKnowledge --> S3
    MCPEmployee --> HRIS
    MCPTicket --> TMS
    MCPApproval --> AMS
    MCPNotify --> NotifAPI
    MCPAdmin --> Aurora
    MCPAdmin --> OpenSearch

    ChainlitApp --> Redis
```

## Key Components

| Module | File(s) | Responsibility |
|---|---|---|
| `app.py` | `app.py` | Chainlit entry point; builds agent per session; dispatches turns |
| `ReactAgent` | `agent/react_agent.py` | Async ReAct loop; tool routing; trace recording; citation extraction |
| `McpRegistry` | `agent/mcp_registry.py` | SSE tool discovery at startup; `call_tool()` routing per turn |
| `AgentState` | `agent/agent_state.py` | Per-session mutable state: messages, pending_action, citations, ticket_fields |
| `LocalTools` | `agent/local_tools.py` | In-process ticket state read/update/clear (session-stateful) |
| `TraceModels` | `agent/trace_models.py` | `AgentRunTrace`, `AgentStepTrace` pydantic models |
| `TraceHelpers` | `agent/trace_helpers.py` | Deterministic summary derivation from tool names/args |
| `BACKEND_RESOLVED_TOOLS` | `agent/agent_constants.py` | Frozenset; strips LLM-visible params for security |
| `TTSService` | `services/tts_service.py` | HuggingFace pipeline; saves .wav to S3 |
| `ConversationLogger` | `services/conversation_logger.py` | Structured JSONL → CloudWatch Logs in production |
| MCP Knowledge | `mcp_servers/knowledge/` | PageIndex tree-search + ChromaDB/OpenSearch hybrid retriever |
| MCP Employee | `mcp_servers/employee/` | HRIS adapter; leave balance, WFH quota, notifications |
| MCP Ticket | `mcp_servers/ticket/` | TMS adapter; leave and WFH ticket lifecycle |
| MCP Approval | `mcp_servers/approval/` | AMS adapter; approve/reject with confirmation |
| MCP Notify | `mcp_servers/notify/` | Notification API adapter; send reminders |
| MCP Admin | `mcp_servers/admin/` | Admin console; policy CRUD, index rebuild |

## AWS Services Used

ECS Fargate (7 services), OpenSearch Serverless, Aurora PostgreSQL, ElastiCache Redis, S3, Secrets Manager.

## Assumptions

- Each MCP server is a separate ECS service and ECR repository.
- `McpRegistry.initialize()` is called once per Chainlit session (`on_chat_start`), not once globally.
- Local tools (ticket state) use Python objects in memory — they do not survive container restarts; Aurora is the durable store.

## Risks / Open Questions

- `McpRegistry.initialize()` opens an SSE connection to all 6 MCP servers per session. At high concurrency this creates many simultaneous connections — consider a singleton registry with connection pooling.

## Production Recommendations

- Move `McpRegistry.initialize()` to application startup (ECS task launch) and share the registry across sessions.
- Add `/health` and `/ready` HTTP endpoints to all MCP servers for ECS health checks.
