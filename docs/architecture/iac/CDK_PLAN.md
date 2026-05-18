# AWS CDK Alternative Plan

> **Note:** Terraform is the recommended IaC tool (see TERRAFORM_PLAN.md). This document describes the CDK alternative for teams that prefer TypeScript CDK.

## When to Choose CDK Over Terraform

| Criteria | Terraform | CDK |
|---|---|---|
| Team familiarity | If team knows HCL | If team knows TypeScript/Python |
| Existing state | Start fresh | Start fresh |
| Custom logic | Terraform functions | Full programming language |
| AWS-native patterns | Good | Excellent (AWS-opinionated constructs) |
| Ecosystem | Large (modules) | Growing |

## CDK Stack Structure

```
iac/
└── cdk/
    ├── bin/
    │   └── app.ts                    # CDK app entry point
    └── lib/
        ├── stacks/
        │   ├── network-stack.ts      # VPC, subnets, endpoints, NAT
        │   ├── data-stack.ts         # Aurora, Redis, OpenSearch, S3
        │   ├── security-stack.ts     # KMS, Secrets Manager, IAM
        │   ├── compute-stack.ts      # ECS Fargate cluster + 7 services
        │   ├── ingress-stack.ts      # ALB, WAF, ACM, OIDC
        │   ├── observability-stack.ts# CloudWatch, X-Ray, Prometheus, Grafana
        │   └── cicd-stack.ts         # CodePipeline, CodeBuild, ECR
        └── constructs/
            ├── mcp-service.ts        # Reusable construct for each MCP server
            └── policy-function.ts    # Reusable IAM policy helper
```

## Example: McpService Construct

```typescript
// lib/constructs/mcp-service.ts
import * as ecs from 'aws-cdk-lib/aws-ecs';
import * as secretsmanager from 'aws-cdk-lib/aws-secretsmanager';

export interface McpServiceProps {
  cluster: ecs.ICluster;
  serviceName: string;
  containerPort: number;
  cpu: number;
  memoryLimitMiB: number;
  secrets: Record<string, secretsmanager.ISecret>;
}

export class McpService extends Construct {
  constructor(scope: Construct, id: string, props: McpServiceProps) {
    super(scope, id);
    // Task definition, service, security group, health check
  }
}
```

## CDK Deployment Commands

```bash
# Bootstrap (one-time per account/region)
cdk bootstrap aws://ACCOUNT_ID/ap-southeast-1

# Deploy staging
cdk deploy --all --context environment=staging

# Deploy production (requires manual approval in pipeline)
cdk deploy --all --context environment=production --require-approval broadening

# Diff before deploy
cdk diff --context environment=production
```

## Pre-Deploy Gates

- Always run `cdk diff` and review before `cdk deploy`
- `cdk diff` must not show unexpected resource replacements (`[~]` is fine; `[-]` requires review)
- Share `cdk diff` output in PR before Director approval
