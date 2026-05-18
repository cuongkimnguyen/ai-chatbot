# Risk Register

| ID | Risk | Likelihood | Impact | Mitigation | Owner |
|---|---|---|---|---|---|
| R01 | No Dockerfile for Chainlit app | Certain (gap exists) | High — blocks deployment | Create multi-stage Dockerfile as first IaC task | Engineering |
| R02 | TTS model download at container start (4 GB, 3–5 min) | High — current behavior | Medium — slow scale-out | Pre-bake model into ECR base image; update weekly | DevOps |
| R03 | `aiportalapi.stu-platform.live` outage or rate limit | Medium | High — agent cannot respond | Add graceful degradation message; circuit breaker; fallback model if available | Engineering |
| R04 | OpenSearch Serverless min 2 OCUs ($350/mo always running) | Certain | Medium — cost overrun | Evaluate provisioned OpenSearch at 3 months if traffic is low | Architecture |
| R05 | McpRegistry re-initialized per session (many SSE connections) | High at scale | Medium — connection exhaustion | Move McpRegistry to singleton at ECS task startup | Engineering |
| R06 | MCP servers have no `/health` endpoints | Certain (not implemented) | Medium — ALB cannot health-check | Implement `/health` on all 6 FastMCP servers | Engineering |
| R07 | JSONL conversation logs lost on container restart | Certain (dev behavior) | Medium — log loss | Migrate to CloudWatch Logs stdout before prod launch | Engineering |
| R08 | Prompt injection via malicious user message | Low (BACKEND_RESOLVED_TOOLS mitigates) | High — data exfiltration | Maintain strict BACKEND_RESOLVED_TOOLS + resolver sync; add new tools carefully | Architecture |
| R09 | `employee_id` mismatch between Okta JWT and HRIS | Medium (integration not tested) | High — wrong data served | Integration test with real Okta + HRIS in staging | QA |
| R10 | NAT Gateway egress cost surprise (OpenAI API traffic) | Medium | Low-Medium — budget overrun | Monitor `NatGatewayBytesOut`; add Budget alert | DevOps |
| R11 | Aurora cold start from 0.5 ACU adds latency | Medium (staging behavior) | Low (staging) / Medium (prod) | Set min ACU to 2 in production; keep-warm scheduled query | DevOps |
| R12 | Policy document re-ingestion not triggered when CMS updates | High (no webhook implemented) | Medium — stale policy data | Implement S3 event trigger → Lambda → ingest pipeline | Engineering |
| R13 | TTS audio files accumulate in S3 without lifecycle rule | Certain if TTS enabled without lifecycle | Low — cost overrun | Enforce S3 lifecycle rule: expire tts-audio after 7 days | DevOps |
| R14 | HuggingFace TTS model security (untrusted weights) | Low | Medium — supply chain risk | Pin model version; verify model hash; monitor HuggingFace advisories | Security |
| R15 | No GPU for TTS in ECS Fargate | Certain — Fargate has no GPU | Low (model runs on CPU slowly) | Benchmark TTS latency on CPU; if unacceptable, use async Lambda + GPU instance | Engineering |
