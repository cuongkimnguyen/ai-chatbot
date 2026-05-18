# 08 — Database / Data Architecture Diagram

## Purpose

Documents all persistent data stores, their schemas (high-level), replication, backup, lifecycle, and migration strategy.

## Diagram

```mermaid
flowchart TD
    subgraph VectorStore["Vector Search — Amazon OpenSearch Serverless"]
        OS["Collection: policy-knowledge\nType: VectorSearch\n2 OCUs minimum\nKMS encrypted"]
        OS_idx["Index: policy_chunks\n• id (keyword)\n• content (text)\n• embedding (knn_vector, 3072 dims)\n• source_path (keyword)\n• section (keyword)\n• effective_date (date)\n• status (keyword)"]
        OS --> OS_idx
    end

    subgraph RelDB["Relational — Aurora PostgreSQL Serverless v2"]
        Aurora["Cluster\n0.5–16 ACUs\nMulti-AZ writer\nSSL required\nKMS encrypted"]
        AuroraTables["Tables\n• employees (id, name, department, manager_id)\n• leave_balances (employee_id, type, days_remaining)\n• wfh_quotas (employee_id, used, quota)\n• tickets (id, type, employee_id, status, fields_json, created_at)\n• approvals (id, ticket_id, approver_id, status, decided_at)\n• notifications (id, employee_id, message, channel, sent_at)\n• conversation_history (session_id, turn_id, messages_json, trace_json)"]
        Aurora --> AuroraTables
    end

    subgraph Cache["Session Cache — ElastiCache Redis"]
        Redis["Cluster: t4g.micro\n1 primary + 1 replica\nTLS + auth token\nTTL: 1800s (30 min)"]
        RedisKeys["Key pattern:\nagent_state:{session_id} → AgentState JSON\nrate_limit:{employee_id} → counter"]
        Redis --> RedisKeys
    end

    subgraph ObjectStore["Object Storage — Amazon S3"]
        S3Docs["Bucket: policy-docs\nSSE-KMS\nVersioning: enabled\nEvent → Lambda (re-ingest trigger)"]
        S3Audio["Bucket: tts-audio\nSSE-KMS\nLifecycle: expire after 7 days\nPresigned URLs only"]
        S3Logs["Bucket: access-audit-logs\nSSE-KMS\nObject Lock WORM\nLifecycle: Glacier after 90 days"]
    end

    subgraph Backup["Backup & Recovery"]
        AuroraSnap["Aurora Automated Backups\nRetention: 7 days\nPoint-in-time recovery"]
        OsSnap["OpenSearch Serverless\nAuto snapshots (daily)"]
        S3Versioning["S3 Versioning\n(policy-docs bucket)"]
    end

    MCPKnowledge["mcp-knowledge"] --> OS
    MCPEmployee["mcp-employee"] --> Aurora
    MCPTicket["mcp-ticket"] --> Aurora
    MCPApproval["mcp-approval"] --> Aurora
    MCPNotify["mcp-notify"] --> Aurora
    MCPAdmin["mcp-admin"] --> Aurora
    MCPAdmin --> OS
    Chainlit["Chainlit App"] --> Redis
    Chainlit["Chainlit App"] --> Aurora

    Aurora --> AuroraSnap
    OS --> OsSnap
    S3Docs --> S3Versioning
```

## Data Migration Strategy

| Phase | Source | Target | Tool |
|---|---|---|---|
| Phase 1 (dev) | ChromaDB (local) | ChromaDB (Docker) | In-container |
| Phase 2 (staging) | ChromaDB Docker | Amazon OpenSearch Serverless | Custom ingest script (re-embed + upsert) |
| Phase 2 (staging) | JSONL files (`./logs/`) | Aurora `conversation_history` table | One-time migration script |
| Phase 3 (prod) | Staging OpenSearch | Production OpenSearch collection | Index snapshot restore |

## Data Retention Policy

| Data | Retention | Enforcement |
|---|---|---|
| Policy documents (S3) | Indefinite (versioned) | S3 versioning + lifecycle |
| TTS audio (S3) | 7 days | S3 lifecycle rule |
| ALB/audit logs (S3) | 90 days active, then Glacier | S3 lifecycle rule |
| Conversation history (Aurora) | 1 year | Aurora scheduled purge job |
| Agent traces (CloudWatch) | 30 days | Log group retention setting |
| Redis sessions | 30 minutes per session | TTL on key |

## AWS Services Used

Amazon OpenSearch Serverless, Aurora PostgreSQL Serverless v2, ElastiCache Redis, S3, AWS Backup, KMS.

## Assumptions

- `text-embedding-3-large` produces 3072-dimensional vectors; OpenSearch index `knn_vector` dimension must match.
- Aurora Serverless v2 minimum ACU of 0.5 is sufficient for staging; production minimum should be 2 ACUs.
- Phase 1 does not use Aurora — conversation history is JSONL on disk; Phase 2 migrates.

## Risks / Open Questions

- OpenSearch Serverless does not support in-place index mapping changes; re-ingestion is required if embedding dimensions change.
- Aurora cold start from 0 ACUs adds latency; set minimum to 0.5 ACUs with a keep-warm scheduled query.

## Production Recommendations

- Enable Aurora Performance Insights with 7-day retention.
- Set up AWS Backup plan covering Aurora + OpenSearch with cross-region copy to a secondary region.
- Use S3 Inventory reports on the policy-docs bucket to audit document versions.
