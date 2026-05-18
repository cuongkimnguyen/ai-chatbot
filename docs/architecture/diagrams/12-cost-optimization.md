# 12 — Cost Optimization Diagram

## Purpose

Identifies the primary cost drivers, provides monthly estimates, and documents controls to prevent cost overruns.

## Cost Driver Breakdown

```mermaid
flowchart TD
    TotalCost["Monthly AWS Cost\n(estimated)"]

    TotalCost --> Compute["ECS Fargate\n~$180–$350/mo\n(7 services, 2+ tasks each)"]
    TotalCost --> OpenSearch["OpenSearch Serverless\n~$350–$700/mo\n(2 OCUs minimum = ~$350)"]
    TotalCost --> Aurora["Aurora PostgreSQL\nServerless v2\n~$50–$200/mo\n(0.5–4 ACUs typical)"]
    TotalCost --> NAT["NAT Gateway\n~$80–$200/mo\n(data transfer to OpenAI GW)"]
    TotalCost --> LLM["Custom OpenAI Gateway\nvariable — NOT AWS billed\nbut token budget matters"]
    TotalCost --> Redis["ElastiCache Redis\n~$25/mo\n(t4g.micro x2)"]
    TotalCost --> S3["S3 + Data Transfer\n~$10–$30/mo"]
    TotalCost --> Logs["CloudWatch Logs\n~$20–$60/mo\n(log ingestion + storage)"]
    TotalCost --> Other["ALB + WAF + ECR +\nSecrets Manager + X-Ray\n~$50–$100/mo"]

    Compute --> C1["Right-size ECS tasks\nDisable TTS in staging to save 2 vCPU/6 GB per task"]
    OpenSearch --> O1["Evaluate provisioned OpenSearch domain\nvs Serverless for < 2 OCU workloads"]
    Aurora --> A1["Aurora Serverless auto-pause\nin staging (0 ACU when idle)"]
    NAT --> N1["VPC Endpoints for AWS services\neliminate NAT for S3, CW, ECR, SM"]
    LLM --> L1["Token budget per turn\nmax_tokens cap in API call\nCache embeddings for repeated queries"]
    Logs --> LG1["30-day retention on all log groups\nSampled X-Ray (5% prod, 100% dev only)"]
```

## Estimated Monthly Cost Table

| Service | Staging | Production | Notes |
|---|---|---|---|
| ECS Fargate | $30 | $180–350 | Prod: 2+ tasks, 7 services |
| OpenSearch Serverless | $175 | $350–700 | 2 OCU min always running |
| Aurora Serverless v2 | $10 (paused) | $50–200 | Staging: auto-pause |
| ElastiCache Redis | $15 | $25 | t4g.micro |
| NAT Gateway | $20 | $80–200 | Scales with OpenAI API traffic |
| S3 + transfer | $5 | $10–30 | |
| CloudWatch + X-Ray | $10 | $20–60 | |
| ALB + WAF + misc | $15 | $50–100 | |
| **Total** | **~$280** | **~$765–1,665** | Excludes OpenAI API cost |

> **Largest cost risk**: OpenSearch Serverless minimum 2 OCUs (~$350/month) regardless of traffic. If daily query volume is low, a provisioned `t3.small.search` domain (~$50/month) may be more cost-effective.

## Cost Controls

| Control | Action |
|---|---|
| ECS right-sizing | Start with minimum task sizes; scale based on P95 CPU/memory metrics after 2 weeks in production |
| OpenSearch evaluation | Benchmark query volume after 1 month; switch to provisioned if < 100K queries/day |
| TTS toggle | Feature flag to disable TTS; reduces Chainlit task from 8 GB to 2 GB memory (saves ~$60/month per task) |
| Aurora auto-pause | Enabled in staging; disabled in production (cold start unacceptable) |
| Log retention | 30-day retention on all CloudWatch log groups |
| X-Ray sampling | 5% in production; 100% in staging only |
| NAT elimination | VPC Interface Endpoints for Secrets Manager, CloudWatch, ECR reduce NAT charges |
| Savings Plans | After 3 months of stable production: purchase 1-year Compute Savings Plan for ECS (~30% discount) |
| S3 lifecycle | TTS audio: 7-day expiry; audit logs: 90-day active → Glacier |

## AWS Services Used

Cost Explorer, Budgets (alert at 80%/100% of monthly budget), Trusted Advisor (cost recommendations), Compute Savings Plans (after stabilization).

## Assumptions

- Custom OpenAI gateway costs are billed separately by the gateway operator (not AWS).
- HuggingFace model weights are pre-baked into ECR image; no per-start download cost.
- Staging runs 8 hours/day weekdays only; Aurora auto-pauses overnight.

## Risks / Open Questions

- OpenSearch Serverless pricing can spike if OCUs auto-scale beyond 2 during peak ingestion or search loads. Set an OCU limit and monitor.
- NAT Gateway data processing charges ($0.045/GB) can surprise when LLM responses are large. Monitor `NatGatewayBytesOut` metric.

## Production Recommendations

- Set AWS Budgets alert at $1,000/month with SNS notification to engineering lead.
- Review Cost Explorer monthly; tag all resources with `CostCenter` for accurate allocation.
- After 90 days of production traffic, evaluate Reserved Instances for ElastiCache and Compute Savings Plans for ECS.
