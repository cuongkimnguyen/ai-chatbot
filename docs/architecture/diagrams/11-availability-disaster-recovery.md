# 11 — Availability / Disaster Recovery Diagram

## Purpose

Documents the Multi-AZ deployment, Auto Scaling configuration, RTO/RPO targets, failover behavior, and backup/restore procedures.

## Multi-AZ Architecture

```mermaid
flowchart TD
    User["👤 User"] --> R53["Route 53\nHealth-check failover"]
    R53 --> ALB["Multi-AZ ALB"]

    subgraph Region["Primary Region (ap-southeast-1)"]
        subgraph AZA["Availability Zone A"]
            ChainlitA["Chainlit Tasks\n(min 1)"]
            MCPA["MCP Tasks AZ-a\n(min 1 each)"]
            AuroraW["Aurora Writer\n(primary)"]
            RedisP["Redis Primary"]
        end

        subgraph AZB["Availability Zone B"]
            ChainlitB["Chainlit Tasks\n(min 1)"]
            MCPB["MCP Tasks AZ-b\n(min 1 each)"]
            AuroraR["Aurora Standby\n(auto-failover ~30s)"]
            RedisR["Redis Replica"]
        end

        ALB --> ChainlitA
        ALB --> ChainlitB
        ChainlitA --> MCPA
        ChainlitB --> MCPB
        MCPA --> AuroraW
        MCPB --> AuroraW
        AuroraW -. "synchronous replication" .-> AuroraR
        RedisP -. "async replication" .-> RedisR
    end

    subgraph Backup["Backup Targets"]
        AuroraSnap["Aurora Snapshots\n7-day retention\nPITR enabled"]
        S3CR["S3 Cross-Region Backup\n(policy-docs + audit-logs)\nap-southeast-2"]
        OSSnap["OpenSearch Snapshots\ndaily auto + manual before ingest"]
    end

    AuroraW --> AuroraSnap
    AuroraSnap --> S3CR
    S3CR --> S3CR
```

## Auto Scaling Configuration

| Service | Metric | Scale-Out | Scale-In | Min | Max |
|---|---|---|---|---|---|
| chainlit-app | ALBRequestCountPerTarget > 100 | +2 tasks | -1 task | 2 | 10 |
| mcp-knowledge | ECSServiceAverageCPUUtilization > 70% | +1 task | -1 task | 1 | 3 |
| mcp-{employee,ticket,approval,notify} | ECSServiceAverageCPUUtilization > 70% | +1 task | -1 task | 1 | 3 |
| mcp-admin | Manual only | — | — | 1 | 2 |
| Aurora Serverless v2 | Automatic | 0.5 → 16 ACUs | Automatic | 0.5 ACU | 16 ACU |

## RTO / RPO Targets

| Component | RPO | RTO | Recovery Mechanism |
|---|---|---|---|
| Chainlit App (ECS) | 0 (stateless) | < 3 min | ECS Service auto-restart; ALB health check removes failed tasks |
| MCP Servers (ECS) | 0 (stateless) | < 3 min | Same as Chainlit |
| Aurora PostgreSQL | < 1 min | < 30 sec (AZ failure) / < 15 min (region failure) | Multi-AZ auto-failover; cross-region snapshot restore |
| ElastiCache Redis | < 5 min data loss | < 1 min | Redis Replica promoted; sessions expire and rebuild |
| OpenSearch Serverless | < 24 hours (daily snapshot) | < 60 min | Snapshot restore + re-ingest recent documents |
| S3 Policy Docs | 0 (versioned) | < 5 min | S3 versioning; cross-region replication |

## Failover Runbook (Aurora)

```mermaid
sequenceDiagram
    participant CW as CloudWatch Alarm
    participant RDS as Aurora Multi-AZ
    participant R53 as Route 53
    participant App as Application

    CW->>RDS: Aurora writer health check fails
    RDS->>RDS: Automatic failover initiated (~30s)
    RDS->>R53: Writer endpoint DNS updated
    App->>App: Connection retry with exponential backoff
    App->>RDS: Reconnect to new writer
    Note over App,RDS: App must implement retry logic\n(SQLAlchemy pool_pre_ping=True)
```

## AWS Services Used

ALB (Multi-AZ), ECS Fargate (Multi-AZ task placement), Aurora PostgreSQL Serverless v2 (Multi-AZ), ElastiCache Redis (Multi-AZ), Route 53 (health checks), S3 (cross-region replication), AWS Backup, CloudWatch (alarms triggering runbook notifications).

## Assumptions

- ECS task placement strategy is `spread` across AZs.
- Aurora automatic failover is configured; application connection string uses the cluster endpoint (not instance endpoint).
- Redis is not used for durable data — session loss on Redis failure is acceptable (user re-authenticates).

## Risks / Open Questions

- OpenSearch Serverless RPO of 24 hours means up to a day of policy ingestions could be lost. If policy updates are frequent, add real-time backup or continuous ingestion auditing.
- HuggingFace TTS model (~4 GB) is downloaded at container start; if ECS scales out rapidly during an incident, model download adds 3–5 minutes to task start time. Pre-bake into ECR image to reduce this.

## Production Recommendations

- Set ECS minimum task count to 2 across 2 AZs to ensure zero-downtime during single-AZ failures.
- Test Aurora failover quarterly using `aws rds failover-db-cluster` in staging.
- Configure Route 53 health checks on the ALB endpoint with 3-second intervals.
- Document and practice the cross-region restore runbook for OpenSearch annually.
