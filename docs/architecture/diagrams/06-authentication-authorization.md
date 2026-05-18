# 06 — Authentication & Authorization Diagram

## Purpose

Documents the login flow, JWT propagation, session identity binding, and the BACKEND_RESOLVED_TOOLS security model that prevents prompt injection from controlling sensitive write actions.

## Login and Session Flow

```mermaid
sequenceDiagram
    actor User as 👤 Employee (browser)
    participant ALB as ALB (OIDC listener)
    participant Okta as Okta IdP
    participant Chainlit as Chainlit App
    participant State as AgentState

    User->>ALB: GET /  (no session cookie)
    ALB->>ALB: Detect unauthenticated request
    ALB->>User: 302 Redirect → Okta /authorize
    User->>Okta: Authenticate (credentials / MFA)
    Okta-->>ALB: Authorization code callback
    ALB->>Okta: Exchange code → ID token + access token
    Okta-->>ALB: JWT (sub=employee_id, groups=[...])
    ALB->>ALB: Set encrypted session cookie
    ALB->>Chainlit: Forward request\n+ x-amzn-oidc-data (JWT payload)\n+ x-amzn-oidc-identity (email)
    Chainlit->>Chainlit: on_chat_start:\nextract employee_id from header
    Chainlit->>State: AgentState(authenticated_employee_id=employee_id)
    Note over Chainlit,State: employee_id is NEVER taken from user message
```

## Request Authorization Flow

```mermaid
sequenceDiagram
    actor User as 👤 User
    participant Chainlit as Chainlit App
    participant Agent as ReactAgent
    participant Resolver as _PARAM_RESOLVERS
    participant MCP as MCP Tool Server
    participant Backend as Backend System (HRIS/TMS/AMS)

    User->>Chainlit: "Check my leave balance"
    Chainlit->>Agent: run_turn(message, state)
    Agent->>Agent: LLM selects tool: check_leave_balance\n(schema shows empty params — LLM cannot inject employee_id)
    Agent->>Resolver: _resolve_leave_balance(state, ctx)
    Resolver-->>Agent: {employee_id: state.authenticated_employee_id}
    Agent->>MCP: call_tool("check_leave_balance", {employee_id: "E12345"})
    MCP->>Backend: GET /employees/E12345/leave-balance
    Backend-->>MCP: {balance: 12, unit: "days"}
    MCP-->>Agent: "You have 12 days of leave remaining."
    Agent-->>Chainlit: answer
    Chainlit-->>User: "You have 12 days of leave remaining."
```

## BACKEND_RESOLVED_TOOLS Security Model

```mermaid
flowchart TD
    LLM["LLM\n(sees empty param schema)"]
    Resolver["_PARAM_RESOLVERS\n(pure functions)"]
    State["AgentState\n(authenticated_employee_id\npending_action)"]
    MCP["MCP Tool Server\n(receives resolved params)"]

    LLM -->|"selects tool (intent only)"| Resolver
    State -->|"authoritative values"| Resolver
    Resolver -->|"resolved params dict"| MCP

    LLM -.->|"LLM args DISCARDED\nfor backend-resolved tools"| X["❌ Not used"]
```

| Tool Category | Param Source | Example |
|---|---|---|
| Read-only self-service | `state.authenticated_employee_id` | `check_leave_balance` |
| Write with pending state | `state.pending_action` (user-confirmed) | `submit_wfh_request` |
| Leave ticket creation | `TicketContext.fields` + `state.authenticated_employee_id` | `create_leave_ticket` |
| Approval actions | `state.pending_action.approval_id` | `approve_request` |
| Notification | `state.pending_action.target_employee_id` | `send_reminder` |

## Role-Based Access

| Okta Group Claim | Allowed Capabilities |
|---|---|
| `policy-readers` | Policy search, Q&A |
| `employees` | Self-service (leave, WFH, notifications) |
| `managers` | Approve/reject, view team requests |
| `hr-admins` | Admin console, policy management, index rebuild |

> **Assumption**: Group claims are extracted from the JWT by the Chainlit app and stored in `AgentState.roles`. MCP servers enforce capability checks using these roles.

## AWS Services Used

ALB (OIDC authentication), Okta (external IdP), Secrets Manager (Okta client secret + redirect URI), CloudTrail (audit of write actions).

## Assumptions

- Okta is configured as the OIDC provider in the ALB listener rule.
- The `employee_id` claim in the Okta JWT matches the HRIS employee ID field exactly.
- ALB handles token refresh; Chainlit does not manage OAuth state.

## Risks / Open Questions

- If the `x-amzn-oidc-data` header is missing (direct internal call bypassing ALB), the app must reject the request. Add a guard in `on_chat_start`.
- Managers approving on behalf of others: ensure `get_pending_approvals` scopes to `approver_id = state.authenticated_employee_id` only.

## Production Recommendations

- Add an explicit check in `on_chat_start`: if `x-amzn-oidc-data` is absent, return HTTP 401 immediately.
- Log every write-action confirmation event to CloudTrail with `employee_id`, `action`, `timestamp`, `outcome`.
- Rotate the Okta client secret in Secrets Manager on a 90-day schedule using automatic rotation.
