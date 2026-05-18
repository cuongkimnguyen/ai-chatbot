# Environment Strategy

## Overview

Three environments: **dev**, **staging**, **production**. Each has different infrastructure scale, cost profile, and deployment gates.

## Environment Comparison

| Dimension | Dev | Staging | Production |
|---|---|---|---|
| Infrastructure | Docker Compose (local) | ECS Fargate (AWS) | ECS Fargate (AWS) |
| AWS Account | Personal / sandbox | Shared staging account | Dedicated production account |
| VPC | None (localhost) | Shared VPC | Dedicated VPC |
| ECS Tasks | N/A | 1 task/service | 2 min/service, Multi-AZ |
| Aurora | None (JSONL logs) | Serverless v2, auto-pause (0 ACU) | Serverless v2, min 2 ACU, Multi-AZ |
| Redis | None | t4g.micro, single node | t4g.micro, 1 replica |
| OpenSearch | ChromaDB Docker | Serverless, 1 OCU | Serverless, 2 OCU min |
| ALB | None | ALB + OIDC | ALB + OIDC + WAF |
| TTS | Enabled (local model) | Disabled (2 GB task memory) | Optional (feature flag) |
| Auth | None (hardcoded employee_id) | Okta OIDC (test tenant) | Okta OIDC (production tenant) |
| Logging | JSONL file (`./logs/`) | CloudWatch Logs (30-day) | CloudWatch Logs (30-day) |
| Backups | None | Daily Aurora snapshots (1 day) | Daily Aurora snapshots (7 days) |
| Monitoring | None | Basic CloudWatch alarms | Full alarm set + Grafana |
| Deployment | `docker compose up` | Manual `ecs update-service` or CodePipeline | CodePipeline + Blue/Green |
| Cost | ~$0/month | ~$280/month | ~$765–1,665/month |

## Promotion Gates

```
Dev → Staging:
  ✅ All pytest tests pass
  ✅ ruff + mypy clean
  ✅ PR reviewed and merged to main
  ✅ ECR image scan: no HIGH/CRITICAL
  ✅ ECS staging deploy succeeds
  ✅ Smoke tests pass

Staging → Production:
  ✅ All staging gates above
  ✅ Integration tests pass (Okta OIDC, HRIS mock, TMS mock)
  ✅ Director architecture review (if topology changed)
  ✅ Manual approval in CodePipeline
  ✅ Blue/Green deployment with health check validation
```

## Feature Flags

| Flag | Dev | Staging | Production |
|---|---|---|---|
| `TTS_ENABLED` | true | false | configurable |
| `DEMO_MODE` | true | false | false |
| `LOG_FORMAT` | text | json | json |
| `XRAY_ENABLED` | false | true (100% sample) | true (5% sample) |
| `AURORA_ENABLED` | false | true | true |

## Secrets Per Environment

All environments use Secrets Manager. Separate secrets per environment namespace:

```
/internal-policy/dev/openai-api-key
/internal-policy/staging/openai-api-key
/internal-policy/production/openai-api-key
```

Dev pulls from `.env` locally (`.env` is git-ignored and never committed).

## Cost Controls Per Environment

- **Staging**: Aurora auto-pauses overnight. ECS services scale to 0 outside business hours via scheduled scaling.
- **Production**: Aurora minimum 2 ACUs (no cold start). ECS minimum 2 tasks always running.
- **Shared**: S3 lifecycle policies enforced in all environments from day 1.
