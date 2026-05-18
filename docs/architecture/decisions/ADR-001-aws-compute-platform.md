# ADR-001: AWS Compute Platform — ECS Fargate

**Status:** Accepted  
**Date:** 2026-05-08  
**Deciders:** Architecture Team

## Context

The application consists of 7 containerized services (1 Chainlit app + 6 FastMCP servers) currently running via Docker Compose. We need a production compute platform that supports:

- Independent scaling of each service
- No server management overhead
- Docker container compatibility (existing Dockerfiles for 6 MCP servers)
- Async Python workloads (asyncio, SSE connections)

## Decision

Use **AWS ECS Fargate** for all 7 services.

## Alternatives Considered

| Option | Pro | Con |
|---|---|---|
| ECS Fargate | No server management; native Docker; per-task billing; integrates with ALB, ECR, CloudWatch | Higher per-vCPU cost than EC2 for steady-state workloads |
| EKS (Kubernetes) | Industry standard; rich ecosystem | Operational complexity for a 7-service app; overkill for current scale |
| EC2 Auto Scaling | Cheapest at sustained high load | Server management; patching overhead |
| Lambda | Cheapest for bursty traffic | Cold start; 15-min timeout; SSE connections not supported |
| App Runner | Simplest setup | Limited networking control; no sidecar support; less observability |

## Consequences

- Each service gets an independent ECS Service, Task Definition, and ECR repository.
- Service discovery uses AWS Cloud Map or direct VPC DNS (internal ALB for MCP-to-Chainlit if needed).
- ECS Exec enables interactive debugging without SSH.
- Chainlit app requires 8 GB memory per task (TTS model); this is the largest cost driver.

## Review Trigger

Revisit if monthly ECS Fargate cost exceeds $500 with stable traffic — EC2 Spot Instances or Savings Plans may be more economical.
