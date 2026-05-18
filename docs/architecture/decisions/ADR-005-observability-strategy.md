# ADR-005: Observability Strategy

**Status:** Accepted  
**Date:** 2026-05-08  
**Deciders:** Architecture Team

## Context

The agent loop has multi-step tool execution per turn. Debugging requires per-turn, per-step visibility. Current logging is JSONL to local disk — not suitable for production multi-task ECS deployment.

## Decisions

### 1. Structured Logging → CloudWatch Logs

Replace JSONL file logging with structured JSON stdout. ECS sends stdout to CloudWatch Logs via `awslogs` log driver. Log group per service with 30-day retention.

Existing `AgentRunTrace` / `AgentStepTrace` pydantic models are already well-suited for JSON serialization — serialize the full trace per turn.

### 2. Custom Metrics → Amazon Managed Prometheus

Emit per-turn metrics (latency, token usage, tool call count) using Prometheus client library. Amazon Managed Prometheus collects and Amazon Managed Grafana visualizes. This gives operational dashboards independent of CloudWatch cost.

### 3. Distributed Tracing → AWS X-Ray

Instrument `ReactAgent._react_loop` with X-Ray subsegments per tool call. This enables the X-Ray service map to show which MCP servers are called per turn and their latency contributions. Sampling: 5% in production, 100% in staging.

### 4. Alerting → CloudWatch Alarms → SNS → Slack / PagerDuty

Six critical alarms covering: ALB 5XX rate, ECS task count, agent P95 latency, LLM API errors, Aurora connections, OpenSearch search latency. SNS routes to Slack `#alerts` channel and PagerDuty for on-call.

## Consequences

- `ConversationLogger` must be updated to write to stdout (structured JSON) instead of a local JSONL file.
- X-Ray SDK added as a dependency (`aws-xray-sdk`).
- Prometheus client library added as a dependency (`prometheus-client`).
- Amazon Managed Prometheus and Grafana workspaces provisioned via Terraform.

## Review Trigger

If CloudWatch Logs cost exceeds $100/month, reduce retention or move to S3 + Athena for historical queries.
