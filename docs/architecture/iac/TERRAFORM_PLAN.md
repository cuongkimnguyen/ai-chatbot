# Terraform Implementation Plan

## Repository Structure

```
iac/
└── terraform/
    ├── environments/
    │   ├── staging/
    │   │   ├── main.tf
    │   │   ├── variables.tf
    │   │   └── terraform.tfvars
    │   └── production/
    │       ├── main.tf
    │       ├── variables.tf
    │       └── terraform.tfvars
    └── modules/
        ├── vpc/                    # VPC, subnets, IGW, NAT, VPC endpoints
        ├── ecs-cluster/            # ECS Fargate cluster, CloudWatch Container Insights
        ├── ecs-service/            # Reusable module for each ECS service
        ├── alb/                    # ALB, HTTPS listener, OIDC, WAF association
        ├── aurora/                 # Aurora PostgreSQL Serverless v2, parameter group
        ├── redis/                  # ElastiCache Redis
        ├── opensearch/             # OpenSearch Serverless collection + VPC access policy
        ├── s3/                     # S3 buckets with lifecycle policies
        ├── ecr/                    # ECR repositories with scan-on-push
        ├── secrets/                # Secrets Manager secrets (values injected externally)
        ├── kms/                    # KMS CMKs for each data store
        ├── iam/                    # ECS task roles, CodePipeline role
        ├── cloudwatch/             # Log groups, alarms, dashboards, SNS
        ├── prometheus/             # Amazon Managed Prometheus workspace
        ├── grafana/                # Amazon Managed Grafana workspace
        └── cicd/                   # CodePipeline, CodeBuild, CodeDeploy
```

## Remote State Configuration

```hcl
# iac/terraform/environments/staging/main.tf
terraform {
  backend "s3" {
    bucket         = "internal-policy-tfstate"
    key            = "staging/terraform.tfstate"
    region         = "ap-southeast-1"
    dynamodb_table = "internal-policy-tfstate-lock"
    encrypt        = true
  }
}
```

## Module Instantiation Order

1. `kms` — create encryption keys first (other modules reference key ARNs)
2. `vpc` — networking foundation
3. `secrets` — create secret placeholders (values injected via CI/CD or manually)
4. `ecr` — repositories needed before images can be pushed
5. `aurora` — data layer (depends on VPC subnets)
6. `redis` — data layer (depends on VPC subnets)
7. `opensearch` — data layer (depends on VPC, KMS)
8. `s3` — object storage (depends on KMS)
9. `iam` — ECS task roles (depends on secret ARNs, S3 bucket ARNs, OpenSearch ARN)
10. `ecs-cluster` — ECS cluster (depends on VPC)
11. `alb` — ALB (depends on VPC, ACM cert)
12. `ecs-service` × 7 — one per service (depends on cluster, ALB, IAM roles, secrets)
13. `cloudwatch` — log groups, alarms (depends on ECS services for alarm dimensions)
14. `prometheus` + `grafana` — observability dashboards
15. `cicd` — CodePipeline (depends on ECR, ECS services)

## Key Terraform Variables

```hcl
variable "aws_region"           { default = "ap-southeast-1" }
variable "environment"          { default = "staging" }
variable "vpc_cidr"             { default = "10.0.0.0/16" }
variable "okta_client_id"       { sensitive = true }
variable "okta_issuer"          { }
variable "domain_name"          { default = "policy-assistant.internal.company.com" }
variable "acm_certificate_arn"  { }
variable "chainlit_image_tag"   { default = "latest" }
variable "tts_enabled"          { default = false }  # Set to true when TTS is tested
variable "chainlit_memory"      { default = 2048 }   # Override to 8192 when tts_enabled=true
variable "aurora_min_acu"       { default = 0.5 }
variable "aurora_max_acu"       { default = 16 }
variable "opensearch_min_ocu"   { default = 2 }
```

## Implementation Steps

1. **Bootstrap** — create S3 bucket and DynamoDB table for remote state (one-time manual step)
2. **KMS + Secrets** — create CMKs and empty Secrets Manager secrets; inject actual values manually
3. **Networking** — `terraform apply` vpc module in staging
4. **Data layer** — `terraform apply` aurora, redis, opensearch, s3 modules
5. **Compute** — `terraform apply` ecs-cluster, alb, ecs-service modules
6. **CI/CD** — `terraform apply` cicd module; connect GitHub via CodeStar Connection
7. **Observability** — `terraform apply` cloudwatch, prometheus, grafana modules
8. **Validate** — run smoke tests, verify CloudWatch logs, test ALB OIDC flow

## Pre-Apply Gates

- Always run `terraform plan` and review output before `apply`
- `terraform plan` must show zero resource deletions for a change that should only add
- Share `terraform plan` output in PR for Director review
- Never run `terraform apply -auto-approve` in production
