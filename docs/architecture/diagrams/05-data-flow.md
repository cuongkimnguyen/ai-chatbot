# 05 — Data Flow Diagram

## Purpose

Traces a complete user turn end-to-end: from browser message to LLM reasoning, tool execution, and response delivery. Also covers the policy ingestion flow.

## Primary Turn Flow

```mermaid
sequenceDiagram
    actor User as 👤 User (browser)
    participant ALB as ALB (OIDC)
    participant Chainlit as Chainlit App
    participant Agent as ReactAgent
    participant LLM as OpenAI Gateway
    participant MCP as MCP Tool Server
    participant DS as Data Store (OpenSearch / Aurora)
    participant Redis as ElastiCache Redis
    participant TTS as TTS Service
    participant S3 as S3
    participant CW as CloudWatch Logs

    User->>ALB: HTTPS message (JWT cookie)
    ALB->>ALB: Validate OIDC token → extract employee_id
    ALB->>Chainlit: Forward request + x-amzn-oidc-data header
    Chainlit->>Redis: Read session cache (AgentState)
    Redis-->>Chainlit: Cached state (or miss → new state)

    Chainlit->>Agent: run_turn(user_message, state)
    Agent->>LLM: chat.completions.create (messages + tool schemas)
    LLM-->>Agent: assistant message with tool_calls

    loop ReAct iterations (max 10)
        Agent->>Agent: Resolve params (BACKEND_RESOLVED_TOOLS from AgentState)
        Agent->>MCP: call_tool(name, resolved_args) via SSE
        MCP->>DS: query OpenSearch / read Aurora
        DS-->>MCP: results
        MCP-->>Agent: tool result text
        Agent->>Agent: Record AgentStepTrace
        Agent->>LLM: chat.completions.create (updated messages)
        LLM-->>Agent: next response
    end

    Agent-->>Chainlit: (answer, updated_state, AgentRunTrace)
    Chainlit->>Redis: Write updated AgentState
    opt TTS enabled
        Chainlit->>TTS: synthesize(answer)
        TTS->>S3: upload tts-audio/{session}/{turn}.wav
        TTS-->>Chainlit: S3 presigned URL
    end
    Chainlit->>CW: Emit structured log (turn + trace)
    Chainlit-->>ALB: HTTP response (answer + evidence + audio URL)
    ALB-->>User: Rendered chat message
```

## Policy Ingestion Flow

```mermaid
sequenceDiagram
    actor Admin as 👤 HR Admin
    participant CLI as Ingest CLI
    participant Loader as DocumentLoader
    participant Chunker as TextChunker (700/100)
    participant Embed as EmbeddingProvider (text-embedding-3-large)
    participant MCP as mcp-admin :8106
    participant OS as OpenSearch Serverless
    participant S3 as S3 (policy-docs)

    Admin->>CLI: ingest --source path/to/policy.pdf
    CLI->>Loader: load(path)
    Loader->>S3: upload raw document
    Loader-->>CLI: document text
    CLI->>Chunker: chunk(text)
    Chunker-->>CLI: chunks[]
    CLI->>Embed: embed(chunks)
    Embed-->>CLI: vectors[]
    CLI->>MCP: ingest_document(chunks, vectors, metadata)
    MCP->>OS: bulk upsert (id, vector, metadata)
    OS-->>MCP: upsert result
    MCP-->>CLI: ingestion summary
```

## Key Data Flows

| Flow | Source | Sink | Protocol |
|---|---|---|---|
| Chat turn | Browser | Chainlit | HTTPS (ALB) |
| LLM completion | Chainlit/Agent | OpenAI Gateway | HTTPS (NAT) |
| Tool call | Agent | MCP server | SSE (internal VPC) |
| Vector search | mcp-knowledge | OpenSearch Serverless | HTTPS (VPC endpoint) |
| DB read/write | MCP servers | Aurora PostgreSQL | TCP/5432 (private subnet) |
| Session state | Chainlit | ElastiCache Redis | TCP/6379 (private subnet) |
| TTS audio | TTS Service | S3 | HTTPS (VPC Gateway endpoint) |
| Structured logs | Chainlit | CloudWatch Logs | HTTPS (VPC Interface endpoint) |
| Policy ingest | Ingest CLI | OpenSearch + S3 | HTTPS |

## AWS Services Used

ALB, ECS Fargate, ElastiCache Redis, Amazon OpenSearch Serverless, Aurora PostgreSQL, S3, CloudWatch Logs.

## Assumptions

- `authenticated_employee_id` is extracted from the ALB OIDC `x-amzn-oidc-data` header at `on_chat_start` and stored in `AgentState`; never from user input.
- Redis session cache TTL is 30 minutes; sessions expire after inactivity.
- TTS synthesis happens after the agent returns an answer — it does not block the response.

## Risks / Open Questions

- SSE connection per tool call (`McpRegistry.call_tool`) adds overhead; benchmark under concurrent users.
- TTS audio files accumulate in S3; enforce lifecycle policy to delete after 7 days.

## Production Recommendations

- Add request tracing headers (X-Amzn-Trace-Id) to all internal service calls for X-Ray correlation.
- Enforce pre-signed URL expiry of 5 minutes for TTS audio S3 objects.
