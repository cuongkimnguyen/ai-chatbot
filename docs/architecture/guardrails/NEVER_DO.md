# NEVER DO: AWS Architecture Prohibitions

## 1. Never Put Databases in Public Subnets

**Bad:** Aurora RDS with `publicly_accessible = true`.  
**Good:** Aurora in private data subnet (10.0.20.0/24); security group allows inbound 5432 only from `sg-mcp`.

## 2. Never Hardcode Secrets

**Bad:** `OPENAI_API_KEY=sk-xxx` in `.env`, Dockerfile, or source code.  
**Good:** Secrets Manager secret `internal-policy/openai-api-key`; ECS task role reads at startup.

## 3. Never Use 0.0.0.0/0 Except on ALB Port 443

**Bad:** Security group allowing all traffic to ECS tasks or databases.  
**Good:** `sg-chainlit` allows inbound 8080 only from `sg-alb`. `sg-aurora` allows inbound 5432 only from `sg-mcp`.

## 4. Never Skip HTTPS

**Bad:** ALB HTTP-only listener.  
**Good:** ACM certificate on ALB; HTTPS listener with HTTP → HTTPS redirect rule. TLS 1.2+ enforced.

## 5. Never Deploy Without Logs

**Bad:** ECS tasks with no `logConfiguration`.  
**Good:** All task definitions use `awslogs` driver to CloudWatch Logs group `/ecs/internal-policy/{service}`.

## 6. Never Skip Aurora Automated Backups

**Bad:** `backup_retention_period = 0`.  
**Good:** Retention 7 days; Point-In-Time Recovery enabled; Multi-AZ standby for automatic failover.

## 7. Never Use Root Account Credentials for Deployment

**Bad:** CI/CD pipeline using root access keys.  
**Good:** Dedicated `codepipeline-deploy-role` IAM role with least-privilege permissions; no long-lived access keys.

## 8. Never Run Single-AZ for Critical Data

**Bad:** Aurora in a single AZ without standby.  
**Good:** Aurora Multi-AZ; ECS tasks spread across AZ-a and AZ-b; ALB is inherently multi-AZ.

## 9. Never Take `employee_id` from User Input

**Bad:** `args["employee_id"]` passed directly from LLM-generated tool arguments to HRIS API.  
**Good:** `employee_id` always from `state.authenticated_employee_id` (injected by `_PARAM_RESOLVERS`). LLM args discarded for `BACKEND_RESOLVED_TOOLS`.

## 10. Never Make Architecture Changes Without an ADR

**Bad:** Switching from OpenSearch Serverless to provisioned without documenting the decision.  
**Good:** Write and commit an ADR before implementing the change. Get review from at least one team member.

## 11. Never Allow Unlimited CloudWatch Log Retention

**Bad:** Log group with no retention policy (logs accumulate indefinitely and cost grows linearly).  
**Good:** All log groups set to 30-day retention. Audit logs archived to S3 Glacier after 90 days.

## 12. Never Skip ECR Image Scanning

**Bad:** Deploying Docker images without vulnerability scanning.  
**Good:** ECR `scanOnPush = true` on all repositories; CodePipeline gate fails on HIGH/CRITICAL findings.

## 13. Never Add New Write Tools Without a Resolver

**Bad:** New MCP write tool added to `BACKEND_RESOLVED_TOOLS` without a corresponding entry in `_PARAM_RESOLVERS`.  
**Good:** Every entry in `BACKEND_RESOLVED_TOOLS` has an entry in `_PARAM_RESOLVERS`. Both sets must stay in sync.

## 14. Never Deploy TTS Feature Without Memory Limits

**Bad:** Deploying Chainlit with TTS enabled on a task with < 8 GB memory.  
**Good:** Chainlit task definition has 8192 MB memory when TTS is enabled. Use feature flag to disable TTS in low-memory environments.

## 15. Never Commit Terraform State Files

**Bad:** `terraform.tfstate` or `terraform.tfstate.backup` committed to Git.  
**Good:** Remote state in S3 with DynamoDB state locking. `.gitignore` excludes all `.tfstate*` files.
