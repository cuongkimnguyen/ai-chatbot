# 10 — Observability / Monitoring Diagram

## Purpose

Documents logging, metrics, tracing, alerting, and dashboards for the Internal Policy Agent Assistant in production.

## Diagram

```mermaid
flowchart TD
    subgraph Sources["Instrumentation Sources"]
        Chainlit["Chainlit App\nStructured JSON logs\nX-Ray SDK\nPrometheus metrics /metrics"]
        MCP["MCP Servers (x6)\nStructured JSON logs\nX-Ray SDK"]
        ALB["ALB\nAccess logs → S3"]
        ECS["ECS Container Insights\nCPU, memory, task count"]
        Aurora["Aurora Enhanced Monitoring\nSlow query log"]
        Redis["ElastiCache Redis\nMetrics: CacheHits, Evictions"]
    end

    subgraph Logs["Log Aggregation — CloudWatch Logs"]
        CWApp["/ecs/internal-policy/chainlit\n(structured JSON per turn)"]
        CWMCP["/ecs/internal-policy/mcp-*\n(tool call logs)"]
        CWAudit["/internal-policy/audit\n(write-action confirmations)"]
    end

    subgraph Metrics["Metrics — CloudWatch + Prometheus"]
        CWMetrics["CloudWatch Metrics\nECS: CPUUtilization, MemoryUtilization\nALB: TargetResponseTime, HTTPCode_5XX\nAurora: DatabaseConnections\nOpenSearch: SearchLatency"]
        AMP["Amazon Managed Prometheus\nCustom app metrics:\nagent_turn_latency_ms\ntool_call_count\nllm_tokens_used\ntts_synthesis_ms"]
    end

    subgraph Tracing["Distributed Tracing — AWS X-Ray"]
        XRay["X-Ray Service Map\nChainlit → McpRegistry → MCP servers\nSampling: 5%\nAnnotations: session_id, turn_id, tool_name"]
    end

    subgraph Dashboards["Dashboards — CloudWatch + Grafana"]
        CWDash["CloudWatch Dashboard\n• ALB RPS, error rate\n• ECS task health\n• Aurora connections\n• Recent 503s"]
        AMG["Amazon Managed Grafana\n• Agent turn P50/P95/P99 latency\n• Tool call breakdown\n• LLM token budget\n• Active sessions"]
    end

    subgraph Alarms["Alarms → SNS → Slack / Email"]
        A1["ALB 5XX > 1% for 5 min"]
        A2["ECS task count < desired for 2 min"]
        A3["Agent turn P95 latency > 10s"]
        A4["LLM API errors > 5 in 1 min"]
        A5["Aurora connection count > 90%"]
        A6["OpenSearch SearchLatency P99 > 500ms"]
        SNS["SNS Topic\n→ Slack #alerts\n→ PagerDuty (on-call)"]
    end

    Chainlit --> CWApp
    MCP --> CWMCP
    Chainlit --> CWAudit

    Chainlit --> CWMetrics
    ECS --> CWMetrics
    ALB --> CWMetrics
    Aurora --> CWMetrics
    Redis --> CWMetrics

    Chainlit --> AMP
    MCP --> AMP
    AMP --> AMG

    Chainlit --> XRay
    MCP --> XRay
    XRay --> CWDash

    CWMetrics --> CWDash
    CWMetrics --> A1
    CWMetrics --> A2
    CWMetrics --> A3
    CWMetrics --> A4
    CWMetrics --> A5
    CWMetrics --> A6

    A1 --> SNS
    A2 --> SNS
    A3 --> SNS
    A4 --> SNS
    A5 --> SNS
    A6 --> SNS
```

## Log Format (per turn)

```json
{
  "timestamp": "2026-05-08T10:30:00Z",
  "session_id": "sess_abc123",
  "turn_id": 3,
  "employee_id": "E12345",
  "user_message_preview": "What is the WFH policy?",
  "final_response_preview": "The WFH policy allows...",
  "steps": [
    {"tool": "search_knowledge", "duration_ms": 420, "result_summary": "Found 3 chunks"},
    {"tool": null, "is_final": true, "duration_ms": 850}
  ],
  "citations": ["HR-WFH-Policy-v3.pdf"],
  "total_duration_ms": 1270,
  "llm_tokens": {"prompt": 1200, "completion": 180},
  "tts_enabled": false
}
```

## Key Metrics

| Metric | Source | Alert Threshold |
|---|---|---|
| `agent_turn_latency_ms` P95 | App → AMP | > 10,000 ms |
| `tool_call_count` | App → AMP | — |
| `llm_tokens_used` per turn | App → AMP | > 4000 tokens (budget warning) |
| `ALB HTTPCode_5XX_Count` | ALB → CloudWatch | > 1% of requests |
| `ECS CPUUtilization` | ECS → CloudWatch | > 80% for 5 min |
| `DatabaseConnections` | Aurora → CloudWatch | > 90% of max |
| `CacheHitRate` | Redis → CloudWatch | < 50% (investigate) |

## AWS Services Used

CloudWatch Logs, CloudWatch Metrics, CloudWatch Alarms, CloudWatch Dashboards, AWS X-Ray, Amazon Managed Prometheus, Amazon Managed Grafana, SNS, S3 (ALB access logs), ECS Container Insights.

## Assumptions

- The Chainlit app emits structured JSON logs to stdout; ECS FireLens or the CloudWatch Logs driver ships them to CloudWatch.
- X-Ray SDK is added to `app.py` and each MCP server's main module.
- Amazon Managed Grafana is connected to both CloudWatch and Managed Prometheus as data sources.

## Risks / Open Questions

- CloudWatch Logs Insights queries at high volume can be expensive; set a 30-day log retention to control costs.
- X-Ray sampling at 5% may miss low-volume issues in staging — use 100% sampling in staging.

## Production Recommendations

- Create a CloudWatch composite alarm that fires when ANY critical alarm is active — simplifies on-call runbook.
- Add Embedded Metrics Format (EMF) in the agent loop to emit structured metrics inline with logs.
- Configure CloudWatch Logs Insights saved queries for common investigations: slow turns, failed tool calls, 5XX spikes.
