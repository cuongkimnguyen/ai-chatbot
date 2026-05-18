# Code Review Checklist

Use this checklist for every PR that touches application code, Terraform, Dockerfiles, or CI/CD configuration.

## Security

- [ ] No hardcoded secrets, API keys, or credentials anywhere in the diff
- [ ] No new `0.0.0.0/0` security group rules (except ALB port 443 inbound)
- [ ] `employee_id` never taken from user input, query params, or LLM-generated args
- [ ] Any new write/sensitive tool is in `BACKEND_RESOLVED_TOOLS` **and** has a `_PARAM_RESOLVERS` entry
- [ ] Write actions require confirmation before execution (follow `write-action-confirmation.md`)
- [ ] New IAM permissions are least-privilege (specific resource ARNs, not `*`)
- [ ] Secrets Manager secret ARNs are specific (not `arn:aws:secretsmanager:*:*:secret:*`)

## Data Safety

- [ ] No schema changes without a migration script in `iac/migrations/`
- [ ] No `DROP TABLE` / `DELETE FROM` without explicit backup step in the PR description
- [ ] S3 bucket changes preserve existing lifecycle rules
- [ ] Aurora parameter group changes documented in the PR

## Application Quality

- [ ] Tests added or updated for all changed behavior
- [ ] `pytest tests/ --cov=src` passes with coverage ≥ 70%
- [ ] `ruff check src/` passes — no lint errors
- [ ] `mypy src/` passes — no new type errors
- [ ] New MCP servers have `/health` endpoint returning `{"status": "ok"}` with HTTP 200
- [ ] New MCP tools documented in `docs/architecture/diagrams/04-application-component.md`
- [ ] `AgentRunTrace` / `AgentStepTrace` models unchanged unless deliberately versioned

## Infrastructure (Terraform / Docker)

- [ ] `terraform plan` output attached to PR and reviewed
- [ ] No unexpected `destroy` operations in `terraform plan`
- [ ] New ECS task definitions have memory/CPU limits appropriate to the service
- [ ] Chainlit task memory ≥ 8192 MB if TTS is enabled
- [ ] All new Dockerfiles use `python:3.11-slim` base; no `latest` tags
- [ ] `scanOnPush = true` on all new ECR repositories

## Observability

- [ ] New services have `awslogs` log driver configuration
- [ ] New CloudWatch log groups have 30-day retention set
- [ ] New write actions emit to `/internal-policy/audit` log group

## Cost

- [ ] New S3 buckets have lifecycle policies
- [ ] New CloudWatch log groups have retention policies
- [ ] New ECS services have Auto Scaling configured
- [ ] Any new NAT-traversing calls documented (impacts egress cost)

## Documentation

- [ ] Relevant ADR updated or new ADR created if a new decision was made
- [ ] Architecture diagram updated if topology changed
- [ ] `OPEN_QUESTIONS.md` updated if new unknowns discovered during implementation
