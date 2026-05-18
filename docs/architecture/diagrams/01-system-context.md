# 01 — System Context Diagram

## Purpose

Shows every actor and external system that the Internal Policy Agent Assistant interacts with at the boundary level. Useful for scoping integrations and understanding data flows before drilling into AWS services.

## Diagram

```mermaid
flowchart LR
    Employee["👤 Employee\n(Internal Staff)"]
    Manager["👤 Manager / Approver\n(Internal Staff)"]
    Admin["👤 HR/IT Admin\n(Internal Staff)"]

    subgraph System["Internal Policy Agent Assistant"]
        UI["Chainlit Web UI"]
        Agent["ReAct Agent Loop"]
        MCP["MCP Tool Servers\n(knowledge / employee / ticket /\napproval / notify / admin)"]
    end

    OpenAI["Custom OpenAI Gateway\naiportalapi.stu-platform.live\nGPT-5-mini + text-embedding-3-large"]
    ChromaDB["Vector Store\n(ChromaDB dev / OpenSearch prod)"]
    HRIS["HRIS System\n(Employee data, leave balances)"]
    TMS["Ticket Management System\n(Leave / WFH tickets)"]
    AMS["Approval Management System\n(Pending approvals)"]
    NotifSvc["Notification Service\n(Email / Slack reminders)"]
    PolicyCMS["Policy CMS\n(Policy documents, versions)"]
    IdP["Identity Provider\n(Okta / AWS Cognito)"]
    TTS["TTS Engine\nfacebook/mms-tts-eng\n(HuggingFace)"]

    Employee -->|"HTTPS chat"| UI
    Manager -->|"HTTPS chat / approvals"| UI
    Admin -->|"HTTPS admin console"| UI

    UI --> Agent
    Agent --> MCP

    MCP -->|"vector search"| ChromaDB
    MCP -->|"employee data, balances"| HRIS
    MCP -->|"create / read tickets"| TMS
    MCP -->|"approve / reject"| AMS
    MCP -->|"send reminders"| NotifSvc
    MCP -->|"policy doc lookup"| PolicyCMS

    Agent -->|"LLM completions\n+ embeddings"| OpenAI
    Agent -->|"optional audio"| TTS
    UI -->|"SSO login"| IdP
```

## Key Components

| Component | Role |
|---|---|
| Chainlit Web UI | Browser-based chat interface with grouped evidence panels |
| ReAct Agent Loop | Reason+Act orchestrator; calls tools via OpenAI function calling |
| MCP Tool Servers | Six domain-specific FastMCP servers; discovered at startup via SSE |
| Custom OpenAI Gateway | LLM completions and text embeddings; company-managed proxy |
| Vector Store | Semantic policy search; ChromaDB in dev, OpenSearch in production |
| HRIS | Authoritative source for employee IDs, leave balances, WFH quotas |
| TMS | Leave and WFH ticket CRUD |
| AMS | Approval queue reads and approve/reject writes |
| Notification Service | Email and Slack delivery for reminders |
| Policy CMS | Versioned policy documents with effective dates |
| Identity Provider | OIDC/SAML SSO; supplies `employee_id` claim to the agent |
| TTS Engine | On-device HuggingFace model; optional audio output |

## AWS Services Used

None at context level — this diagram shows logical boundaries only.

## Assumptions

- HRIS, TMS, AMS, Notification, and Policy CMS are existing enterprise systems accessed via REST APIs.
- In Phase 1 these are mocked; in production real API clients are injected.
- The identity provider issues a JWT that the ALB OIDC integration validates before requests reach the Chainlit app.

## Risks / Open Questions

- Are HRIS/TMS/AMS APIs inside the same VPC or reached over the internet?
- Does the Policy CMS support webhooks to trigger re-ingestion when documents change?

## Production Recommendations

- Map each external system to a VPC endpoint or dedicated security group egress rule.
- Store all external API credentials in AWS Secrets Manager, not environment variables.
