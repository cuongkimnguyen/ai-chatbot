# Production Readiness Checklist

## Infrastructure

- [ ] VPC created with public/private/data subnets across 2 AZs
- [ ] NAT Gateways deployed (one per AZ)
- [ ] VPC Endpoints created: Secrets Manager, CloudWatch Logs, ECR API, ECR DKR, S3
- [ ] ALB created with HTTPS listener (ACM certificate) and OIDC Okta integration
- [ ] AWS WAF web ACL attached to ALB with OWASP managed rules
- [ ] ECS Fargate cluster created
- [ ] 7 ECS services with task definitions and correct memory/CPU allocations
- [ ] 7 ECR repositories created with `scanOnPush = true`
- [ ] Aurora PostgreSQL Serverless v2 cluster created with Multi-AZ and SSL parameter group
- [ ] ElastiCache Redis cluster created with in-transit encryption and auth token
- [ ] Amazon OpenSearch Serverless collection created (VectorSearch type, VPC access policy)
- [ ] 3 S3 buckets created with SSE-KMS, lifecycle policies, and block public access
- [ ] All data stores encrypted with KMS CMKs (separate keys per service)
- [ ] AWS Secrets Manager secrets created for all credentials

## Application

- [ ] `Dockerfile` created for Chainlit app (does not exist yet — **BLOCKING**)
- [ ] All 7 Docker images build successfully and push to ECR
- [ ] `/health` endpoints implemented on all 6 MCP servers (not yet implemented)
- [ ] `authenticated_employee_id` extracted from `x-amzn-oidc-data` header in `on_chat_start`
- [ ] Application reads all secrets from Secrets Manager at startup
- [ ] `ConversationLogger` updated to write structured JSON to stdout (not JSONL file)
- [ ] Aurora connection strings updated to use Secrets Manager credentials
- [ ] Redis connection string updated to use auth token from Secrets Manager
- [ ] OpenSearch endpoint updated from local ChromaDB to OpenSearch Serverless URL

## CI/CD

- [ ] CodePipeline created with GitHub source integration (CodeStar Connection)
- [ ] CodeBuild project runs `pytest`, `ruff`, `mypy`, Docker build, ECR push
- [ ] ECR image scan gate configured (fail on HIGH/CRITICAL)
- [ ] Staging ECS deployment configured and tested
- [ ] Smoke test suite runs against staging after deploy
- [ ] Manual approval gate before production deployment
- [ ] Blue/Green CodeDeploy configuration for production ECS services
- [ ] Rollback procedure tested in staging

## Observability

- [ ] CloudWatch log groups created with 30-day retention for all services
- [ ] CloudWatch alarms created: ALB 5XX, ECS task count, Aurora connections, P95 latency, LLM errors, OpenSearch latency
- [ ] SNS topic created; Slack and email subscriptions configured
- [ ] AWS X-Ray enabled on Chainlit app and all MCP servers
- [ ] CloudTrail enabled with S3 delivery to audit-logs bucket
- [ ] CloudWatch Dashboard created for operational overview
- [ ] Amazon Managed Prometheus + Grafana workspaces created
- [ ] ECS Container Insights enabled

## Security

- [ ] GuardDuty enabled
- [ ] Security Hub enabled with CIS AWS Foundations Benchmark
- [ ] VPC Flow Logs enabled
- [ ] All IAM roles verified with least-privilege policy review
- [ ] Okta OIDC integration tested end-to-end (login → JWT → employee_id in AgentState)
- [ ] Penetration test or security review completed

## Data

- [ ] Policy documents ingested into OpenSearch Serverless (migrated from ChromaDB)
- [ ] Aurora schema migration scripts created and tested
- [ ] Aurora automated backup tested (restore to point-in-time in staging)
- [ ] OpenSearch snapshot tested (snapshot → restore in staging)
- [ ] Data classification confirmed (PII handling review with legal/compliance)

## Operations

- [ ] Runbook created for Aurora failover
- [ ] Runbook created for ECS task restart
- [ ] Runbook created for LLM gateway outage (graceful degradation message)
- [ ] On-call rotation defined for production alerts
- [ ] AWS Budgets alert configured ($1,000/month threshold)
- [ ] Cost tags applied to all resources
