# 07 — Security Architecture Diagram

## Purpose

Documents every security control layer: network edge, authentication, authorization, secrets, encryption, audit, and threat detection.

## Diagram

```mermaid
flowchart TD
    Internet["Internet"] --> WAF

    subgraph Edge["Edge Security"]
        WAF["AWS WAF\nOWASP managed rules\nrate limit 1000 req/min\nIP reputation list"]
        ACM["ACM Certificate\nTLS 1.2+ only"]
        ALB["ALB\nHTTPS listener\nOIDC with Okta\nencrypted session cookie"]
        WAF --> ALB
        ACM --> ALB
    end

    subgraph AppSec["Application Security"]
        Chainlit["Chainlit App\nECS Task Role (least privilege)\nno hardcoded secrets\nBackend-Resolved param model"]
        MCP["MCP Servers\nECS Task Roles\nseparate roles per server\nno cross-server comms"]
        BackendResolve["BACKEND_RESOLVED_TOOLS\nparam injection from AgentState\nLLM args discarded for write tools"]
    end

    subgraph SecretsMgmt["Secrets Management"]
        SM["AWS Secrets Manager\n• openai-api-key\n• db-credentials\n• okta-client-secret\n• redis-auth-token"]
        KMS["AWS KMS\nCustomer Managed Keys\nauto-rotation 365 days"]
        SM --> KMS
    end

    subgraph DataSec["Data Security (at rest)"]
        OS_enc["OpenSearch Serverless\nKMS encrypted collection"]
        Aurora_enc["Aurora PostgreSQL\nKMS encrypted storage\nSSL-required parameter group"]
        Redis_enc["ElastiCache Redis\nin-transit encryption\nauth token required"]
        S3_enc["S3 Buckets\nSSE-KMS\nBlock Public Access\nObject Lock (audit logs)"]
    end

    subgraph Audit["Audit & Threat Detection"]
        CT["CloudTrail\nManagement + Data events\n→ S3 audit-logs bucket"]
        GD["Amazon GuardDuty\nthreat intelligence\nanomalous API calls"]
        SH["AWS Security Hub\ncentralized findings"]
        CW_Alarms["CloudWatch Alarms\nfailed auth events\nunexpected egress"]
    end

    subgraph NetworkSec["Network Security"]
        SGs["Security Groups\nleast-privilege\nno 0.0.0.0/0 except ALB:443"]
        VPCE["VPC Endpoints\nSecrets Manager, CW, ECR, S3\n(no NAT for AWS services)"]
        FLogs["VPC Flow Logs\n→ S3 / CloudWatch"]
    end

    ALB -->|"employee_id from JWT header"| Chainlit
    Chainlit --> BackendResolve
    Chainlit --> SM
    MCP --> SM
    SM --> AppSec

    Chainlit --> OS_enc
    MCP --> Aurora_enc
    Chainlit --> Redis_enc
    Chainlit --> S3_enc

    ALB --> CT
    Chainlit --> CT
    MCP --> CT

    CT --> SH
    GD --> SH
    SH --> CW_Alarms
```

## Security Controls Summary

| Layer | Control | Implementation |
|---|---|---|
| Edge | DDoS, bot, injection | WAF managed rules + rate limiting |
| Transport | TLS | ACM cert on ALB; TLS 1.2+ enforced |
| Authentication | OIDC SSO | ALB OIDC + Okta; session cookie encrypted |
| Authorization | Role-based | Okta group claims → AgentState.roles |
| Prompt injection | BACKEND_RESOLVED_TOOLS | LLM args discarded for write/sensitive tools |
| Secrets | No hardcoded creds | Secrets Manager; ECS task role reads at runtime |
| Encryption at rest | KMS CMK | Aurora, OpenSearch, S3, Redis |
| Encryption in transit | TLS | All service-to-service comms inside VPC |
| Network isolation | Security groups | Principle of least privilege per tier |
| Audit | CloudTrail | All API calls logged; data events on S3 |
| Threat detection | GuardDuty | Anomaly detection; VPC flow + DNS logs |
| Vulnerability scan | ECR image scanning | On push; high/critical findings block deploy |

## IAM Roles

| Role | Permissions |
|---|---|
| `ecsTaskRole-chainlit` | `secretsmanager:GetSecretValue` (specific ARNs), `s3:PutObject` (tts-audio bucket), `logs:CreateLogStream`, `xray:PutTraceSegments` |
| `ecsTaskRole-mcp-knowledge` | `aoss:APIAccessAll` (specific collection), `s3:GetObject` (policy-docs bucket) |
| `ecsTaskRole-mcp-{employee,ticket,approval,notify}` | `secretsmanager:GetSecretValue` (backend API keys), `rds-db:connect` (specific DB resource) |
| `ecsTaskRole-mcp-admin` | All mcp-knowledge permissions + `rds-db:connect` + `secretsmanager:GetSecretValue` |
| `codepipeline-role` | `ecr:BatchCheckLayerAvailability`, `ecs:RegisterTaskDefinition`, `ecs:UpdateService` |

## AWS Services Used

WAF, ACM, ALB, Secrets Manager, KMS, IAM, CloudTrail, GuardDuty, Security Hub, CloudWatch, VPC Security Groups, VPC Endpoints, VPC Flow Logs, ECR (image scanning).

## Assumptions

- S3 audit log bucket has Object Lock (WORM) enabled to prevent tampering.
- All RDS connections use SSL; `rds.force_ssl=1` set in Aurora parameter group.
- Redis `in-transit-encryption` and `auth-token` are enabled at cluster creation.

## Risks / Open Questions

- Custom OpenAI gateway at `aiportalapi.stu-platform.live` may log request content — confirm data handling policy with gateway operator.
- HuggingFace TTS model is downloaded at container start unless pre-baked into the image — ensure download source is trusted.

## Production Recommendations

- Enable AWS Macie on the policy-docs S3 bucket to detect accidental PII uploads.
- Configure Security Hub with CIS AWS Foundations Benchmark standard.
- Rotate all Secrets Manager secrets on 90-day schedule with automatic rotation lambdas.
- Run `ecr:DescribeImageScanFindings` in CodePipeline; fail build on HIGH/CRITICAL findings.
