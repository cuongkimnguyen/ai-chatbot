# ADR-004: Security and Secrets Strategy

**Status:** Accepted  
**Date:** 2026-05-08  
**Deciders:** Architecture Team

## Context

The application handles employee HR data (leave balances, WFH requests, approvals) — sensitive personal information requiring authentication, authorization, and audit logging. The LLM ReAct loop is a prompt injection surface that must not allow users to execute write actions on behalf of other employees.

## Decisions

### 1. Authentication: ALB OIDC + Okta

ALB handles all authentication before requests reach the Chainlit app. The `x-amzn-oidc-data` header carries a signed JWT with `employee_id` and group claims. The application extracts `employee_id` from this header — never from user input.

**Fallback:** AWS Cognito User Pools if Okta integration is not available.

### 2. Authorization: BACKEND_RESOLVED_TOOLS pattern

For all write and sensitive read tools, parameter schemas are stripped from the LLM-visible function definitions. The agent selects the tool (intent) but all authoritative parameters (`employee_id`, `approval_id`, `pending_action` fields) are injected from `AgentState` by `_PARAM_RESOLVERS`. LLM-generated arguments are discarded for these tools.

This prevents prompt injection attacks where a malicious user message might trick the LLM into calling `check_leave_balance(employee_id="E99999")` for a different employee.

### 3. Secrets: AWS Secrets Manager (no hardcoded credentials)

All secrets (OpenAI API key, DB credentials, Okta client secret, Redis auth token) stored in Secrets Manager. ECS task roles grant `secretsmanager:GetSecretValue` to specific secret ARNs only. No secrets in environment variables, Docker images, or source code.

### 4. Encryption: AWS KMS Customer Managed Keys

Separate CMKs for: Aurora, OpenSearch Serverless, S3 buckets, Secrets Manager. Auto-rotation every 365 days.

### 5. Audit: CloudTrail + Structured Write-Action Logs

Every confirmation-gated write action (ticket creation, approval, WFH request, notification) emits a structured audit log to CloudWatch Logs `/internal-policy/audit` with: `employee_id`, `action`, `target`, `timestamp`, `outcome`. CloudTrail captures all AWS API calls.

## Consequences

- Application code must read secrets at startup via Secrets Manager SDK, not at build time.
- BACKEND_RESOLVED_TOOLS set must be kept in sync with `_PARAM_RESOLVERS` dict in `react_agent.py`.
- Any new write tool added to the system requires a resolver entry and must be added to `BACKEND_RESOLVED_TOOLS`.

## Review Trigger

If a new sensitive tool is added that the current BACKEND_RESOLVED_TOOLS pattern doesn't cover, revisit the security model before deploying.
