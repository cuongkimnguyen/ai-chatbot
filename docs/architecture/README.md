# AWS Architecture Documentation

## System Summary

- **Internal Policy Agent Assistant** — async ReAct agent that answers HR/IT policy questions, manages leave tickets, WFH requests, approvals, and sends notifications.
- **Chainlit** provides the web UI; **6 FastMCP servers** (ports 8101–8106) expose domain tools over SSE.
- **ChromaDB** (self-hosted in dev) handles vector search for policy RAG; production target is **Amazon OpenSearch Serverless**.
- The LLM backend is a **custom OpenAI-compatible gateway** (`aiportalapi.stu-platform.live`) using model `GPT-5-mini` and embedding `text-embedding-3-large`.
- **HuggingFace TTS** (`facebook/mms-tts-eng`) generates optional audio responses — requires GPU-capable or large memory task sizing.
- **No existing auth layer** in the codebase; production requires ALB OIDC with Okta or AWS Cognito.
- No Dockerfile for the main Chainlit app exists yet; one must be created as part of production deployment.
- Conversation turns are logged to JSONL (`./logs/conversations.jsonl`) and agent traces to `./logs/agent_traces.jsonl`; production replaces these with CloudWatch structured logging.

## Architecture Diagram Index

| No | Diagram | Purpose | File |
|---|---|---|---|
| 01 | System Context | Who interacts with the system and what external systems it calls | [01-system-context.md](diagrams/01-system-context.md) |
| 02 | High-Level AWS Architecture | Full AWS service topology | [02-high-level-aws-architecture.md](diagrams/02-high-level-aws-architecture.md) |
| 03 | Network / VPC Architecture | VPC, subnets, security groups, NAT, ALB | [03-network-vpc-architecture.md](diagrams/03-network-vpc-architecture.md) |
| 04 | Application Component | Service decomposition and responsibilities | [04-application-component.md](diagrams/04-application-component.md) |
| 05 | Data Flow | Request lifecycle end-to-end | [05-data-flow.md](diagrams/05-data-flow.md) |
| 06 | Authentication & Authorization | OIDC, session, BACKEND_RESOLVED_TOOLS security | [06-authentication-authorization.md](diagrams/06-authentication-authorization.md) |
| 07 | Security Architecture | WAF, IAM, Secrets Manager, KMS, audit | [07-security-architecture.md](diagrams/07-security-architecture.md) |
| 08 | Database / Data Architecture | OpenSearch, Aurora, S3, Redis, lifecycle | [08-database-data-architecture.md](diagrams/08-database-data-architecture.md) |
| 09 | CI/CD Deployment | Pipeline from commit to ECS Fargate | [09-cicd-deployment.md](diagrams/09-cicd-deployment.md) |
| 10 | Observability / Monitoring | CloudWatch, X-Ray, Prometheus, Grafana | [10-observability-monitoring.md](diagrams/10-observability-monitoring.md) |
| 11 | Availability / Disaster Recovery | Multi-AZ, Auto Scaling, RTO/RPO | [11-availability-disaster-recovery.md](diagrams/11-availability-disaster-recovery.md) |
| 12 | Cost Optimization | Cost drivers and controls | [12-cost-optimization.md](diagrams/12-cost-optimization.md) |

## Main AWS Services

| Service | Role |
|---|---|
| ECS Fargate | Chainlit app + 6 MCP servers (containerized, serverless compute) |
| Application Load Balancer | HTTPS ingress, OIDC authentication with Okta |
| Amazon OpenSearch Serverless | Vector search for policy RAG (replaces dev ChromaDB) |
| Aurora PostgreSQL Serverless v2 | Conversation history, ticket/approval state |
| ElastiCache Redis | Session cache, rate-limit counters |
| Amazon S3 | Policy documents, TTS audio files, ALB access logs, audit logs |
| AWS Secrets Manager | OpenAI API key, DB credentials, Okta client secret |
| AWS KMS | Encryption keys for S3, RDS, OpenSearch |
| CloudWatch | Logs, metrics, alarms, dashboards |
| AWS X-Ray | Distributed tracing across agent turns and tool calls |
| Amazon Managed Prometheus + Grafana | Operational dashboards |
| ECR | Docker images for all 7 services |
| CodePipeline + CodeBuild | CI/CD from GitHub to ECS |
| AWS WAF | Protect ALB from common web attacks |
| Route 53 | DNS for the assistant domain |

## Environment Strategy

Three environments: **dev** (Docker Compose, local), **staging** (ECS Fargate, scaled-down, shared Aurora), **production** (ECS Fargate, Multi-AZ, dedicated Aurora, WAF enabled). See [iac/ENVIRONMENT_STRATEGY.md](iac/ENVIRONMENT_STRATEGY.md).

## Key Assumptions

- The custom OpenAI gateway (`aiportalapi.stu-platform.live`) is reachable from VPC via NAT Gateway; if it becomes internal, a VPC endpoint or PrivateLink would be added.
- TTS is optional and resource-intensive; in production it runs as a separate sidecar or async job rather than blocking the main Chainlit task.
- Okta is the identity provider; Cognito is the fallback option if Okta integration is not available.
- Aurora PostgreSQL Serverless v2 is Phase 2 (not yet implemented); Phase 1 uses ChromaDB + JSONL logging.
- No GPU instances are required if TTS is disabled or moved to an async Lambda/Batch job.

## Open Questions

1. Is `aiportalapi.stu-platform.live` a shared gateway or per-team? Who holds the API key?
2. Will TTS be enabled in production? If yes, what are the latency SLAs?
3. Which identity provider — Okta or AWS Cognito?
4. Is there a data residency requirement that would affect region selection?
5. What is the target RTO/RPO for the production deployment?
6. Is policy document ingestion a scheduled job or a manual trigger?

## Production Readiness Summary

**Current gaps:**
- No Dockerfile for the Chainlit app (only MCP servers have Dockerfiles)
- No authentication layer in code (ALB OIDC handles it, but `authenticated_employee_id` must be extracted from ALB JWT header)
- File-based logging (JSONL) must be replaced with CloudWatch Logs structured output
- No health-check endpoints in MCP servers
- TTS model download (~500 MB) at container startup is too slow for production; needs pre-baked ECR image

## Recommended Next Steps

1. Create `Dockerfile` for the Chainlit app with multi-stage build (base + TTS layer optional).
2. Add `/health` endpoints to all 6 MCP FastMCP servers.
3. Replace JSONL file logging with `logging.handlers` CloudWatch handler.
4. Write Terraform modules for VPC, ECS cluster, ALB, OpenSearch, Aurora.
5. Configure Secrets Manager and update `app.py` to read credentials at startup.
6. Set up ECR repositories and CodePipeline for each of the 7 services.
