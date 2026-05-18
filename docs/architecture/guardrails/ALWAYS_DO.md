# ALWAYS DO: AWS Architecture Practices

## Security

- **Always use IAM least privilege.** ECS task roles grant only the specific Secrets Manager ARNs, S3 bucket paths, and RDS resource IDs they need.
- **Always encrypt sensitive data at rest.** Aurora, OpenSearch Serverless, S3 buckets, and Redis use KMS CMKs.
- **Always use TLS for all traffic.** ALB enforces HTTPS; RDS requires SSL (`rds.force_ssl=1`); Redis uses in-transit encryption.
- **Always store secrets in Secrets Manager.** No credentials in `.env` files, Dockerfiles, source code, or GitHub.
- **Always restrict database access by security group.** Aurora: `sg-aurora` allows inbound 5432 only from `sg-mcp`. No direct developer access from laptop.
- **Always validate `employee_id` source.** Extract from `x-amzn-oidc-data` JWT header only. Never from user message, query parameter, or LLM-generated argument.
- **Always gate write actions with confirmation.** Follow `write-action-confirmation.md` rule: summarize → confirm → execute → audit log.

## Reliability

- **Always deploy to at least 2 AZs.** Minimum 1 ECS task per AZ for the Chainlit app; ECS task placement strategy `spread`.
- **Always set ECS health checks.** Each service must expose a `/health` HTTP endpoint returning 200 with `{"status": "ok"}`.
- **Always configure ALB target group health checks.** Healthy threshold 2, unhealthy threshold 3, interval 30 seconds.
- **Always enable Aurora automated backups.** Retention 7 days, PITR enabled.
- **Always implement connection retry logic.** Application must handle Aurora failover with exponential backoff (SQLAlchemy `pool_pre_ping=True`).

## Observability

- **Always emit structured JSON logs.** All services log to stdout as JSON; ECS `awslogs` driver ships to CloudWatch.
- **Always tag resources.** Every AWS resource tagged: `Environment`, `Service`, `Team`, `CostCenter`.
- **Always set CloudWatch log retention.** 30 days for all application log groups. Audit logs to S3 after 90 days.
- **Always instrument write-action audit events.** Every confirmation-gated action emits to `/internal-policy/audit` with `employee_id`, `action`, `timestamp`, `outcome`.
- **Always include X-Amzn-Trace-Id in tool call logs.** Enables X-Ray correlation across agent turns and MCP server calls.

## Development

- **Always build with a Dockerfile per service.** No single shared image. Each of the 7 services has its own ECR repository and independent versioning.
- **Always run tests before pushing to ECR.** CodeBuild runs `pytest tests/ --cov=src` with coverage gate; build fails if coverage drops below 70%.
- **Always scan ECR images before deploying.** `scanOnPush = true`; pipeline gate on HIGH/CRITICAL findings.
- **Always use Blue/Green ECS deployments for production.** Zero-downtime; automatic rollback on health check failure.

## Cost

- **Always set AWS Budgets alerts.** Alert at 80% and 100% of monthly budget. Notify engineering lead via SNS email.
- **Always set S3 lifecycle policies.** TTS audio: expire after 7 days. Audit logs: Glacier after 90 days.
- **Always use VPC endpoints for AWS services.** Secrets Manager, CloudWatch Logs, ECR, S3 — no NAT for AWS service traffic.
- **Always right-size before purchasing reservations.** Gather 30 days of production metrics before any Savings Plan or Reserved Instance purchase.
