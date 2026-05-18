# 02 — High-Level AWS Architecture Diagram

## Purpose

Shows the complete AWS service topology — networking, compute, data, observability — in one view.

## Diagram

```mermaid
flowchart TD
    User["👤 User (browser)"]

    subgraph Edge["Edge Layer"]
        R53["Route 53\nDNS"]
        WAF["AWS WAF\nweb ACL"]
        ALB["Application Load Balancer\nHTTPS + OIDC (Okta)"]
    end

    subgraph Compute["ECS Fargate Cluster — private subnets"]
        Chainlit["Chainlit App\nECS Service (2 tasks)"]
        MCPKnowledge["mcp-knowledge\n:8101"]
        MCPEmployee["mcp-employee\n:8102"]
        MCPTicket["mcp-ticket\n:8103"]
        MCPApproval["mcp-approval\n:8104"]
        MCPNotify["mcp-notify\n:8105"]
        MCPAdmin["mcp-admin\n:8106"]
    end

    subgraph Data["Data Layer — private subnets"]
        OpenSearch["Amazon OpenSearch\nServerless\nvector search"]
        Aurora["Aurora PostgreSQL\nServerless v2\ntickets, approvals, history"]
        Redis["ElastiCache Redis\nsession cache"]
        S3["Amazon S3\npolicy docs, TTS audio\nalb-logs, audit-logs"]
    end

    subgraph AI["AI / External"]
        OpenAIGW["Custom OpenAI Gateway\naiportalapi.stu-platform.live\n(via NAT)"]
        HuggingFace["HuggingFace TTS\nfacebook/mms-tts-eng\n(in-process)"]
    end

    subgraph Ops["Observability"]
        CW["CloudWatch\nlogs + metrics + alarms"]
        XRay["AWS X-Ray\ntracing"]
        AMP["Amazon Managed\nPrometheus"]
        AMG["Amazon Managed\nGrafana"]
        CT["CloudTrail\naudit log"]
    end

    subgraph Secrets["Security"]
        SM["Secrets Manager\nOpenAI key, DB creds, Okta secret"]
        KMS["AWS KMS\nencryption keys"]
    end

    subgraph CICD["CI/CD"]
        ECR["Amazon ECR\n7 repositories"]
        CP["CodePipeline\n+ CodeBuild"]
    end

    User --> R53
    R53 --> WAF
    WAF --> ALB
    ALB -->|"OIDC authn"| Chainlit

    Chainlit --> MCPKnowledge
    Chainlit --> MCPEmployee
    Chainlit --> MCPTicket
    Chainlit --> MCPApproval
    Chainlit --> MCPNotify
    Chainlit --> MCPAdmin

    MCPKnowledge --> OpenSearch
    MCPKnowledge --> S3
    MCPEmployee --> Aurora
    MCPTicket --> Aurora
    MCPApproval --> Aurora
    MCPNotify --> Aurora
    MCPAdmin --> Aurora
    MCPAdmin --> OpenSearch

    Chainlit --> Redis
    Chainlit --> OpenAIGW
    Chainlit --> HuggingFace
    HuggingFace --> S3

    Chainlit --> CW
    Chainlit --> XRay
    MCPKnowledge --> CW
    ALB --> S3

    CW --> AMP
    AMP --> AMG
    CT --> S3

    SM --> Chainlit
    SM --> MCPKnowledge
    KMS --> OpenSearch
    KMS --> Aurora
    KMS --> S3

    CP --> ECR
    ECR --> Chainlit
    ECR --> MCPKnowledge
```

## Key Components

| Service | Configuration |
|---|---|
| Route 53 | A-record alias to ALB |
| AWS WAF | OWASP managed rule set; rate limit 1000 req/min |
| ALB | HTTPS listener (ACM cert); OIDC with Okta; routes `/` to Chainlit |
| ECS Fargate | 7 services; Chainlit 2 tasks min/10 max; each MCP 1 task min/3 max |
| Amazon OpenSearch Serverless | Collection type: VectorSearch; 2 OCUs minimum |
| Aurora PostgreSQL Serverless v2 | 0.5–16 ACUs; Multi-AZ writer; automated backups 7 days |
| ElastiCache Redis | cluster.t4g.micro; 1 primary + 1 replica |
| S3 | 3 buckets: policy-docs, tts-audio (lifecycle 7d), logs (lifecycle 90d) |
| Secrets Manager | 4 secrets: openai-api-key, db-credentials, okta-client-secret, redis-auth |
| CloudWatch | Log groups per service; 30-day retention; P95 latency alarm |
| AWS X-Ray | Sampling rate 5%; service map across Chainlit + MCP services |

## AWS Services Used

Route 53, CloudFront (optional CDN), WAF, ALB, ECS Fargate, ECR, Aurora PostgreSQL Serverless v2, ElastiCache Redis, Amazon OpenSearch Serverless, S3, Secrets Manager, KMS, CloudWatch, X-Ray, Amazon Managed Prometheus, Amazon Managed Grafana, CloudTrail, CodePipeline, CodeBuild.

## Assumptions

- CloudFront is not included in the initial deployment but can be added for caching static Chainlit assets.
- `aiportalapi.stu-platform.live` is reached via NAT Gateway from private subnets.
- TTS runs in-process inside the Chainlit container; no separate GPU instance required for MVP.

## Risks / Open Questions

- OpenSearch Serverless has minimum 2 OCUs (~$350/month); evaluate if vector search volume justifies it vs. a smaller provisioned OpenSearch domain.
- NAT Gateway egress to the custom OpenAI gateway adds latency and cost; benchmark vs. VPC peering if gateway is internal.

## Production Recommendations

- Enable WAF managed rules from day 1; log all blocked requests to S3.
- Set ALB access logging to the dedicated logs S3 bucket with 90-day lifecycle.
- Tag all resources with `Environment`, `Service`, `Team`, `CostCenter`.
