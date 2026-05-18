# ADR-003: Database and Storage Strategy

**Status:** Accepted  
**Date:** 2026-05-08  
**Deciders:** Architecture Team

## Context

The application uses:
1. **Vector search** for policy RAG (currently ChromaDB, self-hosted)
2. **Relational data** for tickets, approvals, employees, conversation history (currently JSONL files)
3. **Session cache** for AgentState between Chainlit requests
4. **Object storage** for policy documents and TTS audio

## Decisions

### 1. Vector Store: Amazon OpenSearch Serverless (VectorSearch collection)

**Replaces:** Self-hosted ChromaDB Docker container.

**Why:** Managed, scales with query load, native kNN vector search, no index server to maintain, integrates with IAM and VPC access policies.

**Trade-off:** Minimum 2 OCUs (~$350/month) regardless of traffic. If cost is a concern after 3 months, evaluate provisioned OpenSearch `t3.small.search` (~$50/month) for low-volume workloads.

### 2. Relational DB: Aurora PostgreSQL Serverless v2

**Why:** Serverless v2 scales from 0.5 ACUs to 16 ACUs automatically; Multi-AZ built-in; no server management; compatible with standard PostgreSQL drivers (psycopg2/asyncpg).

**Trade-off:** Cold-start latency when scaling up from minimum ACUs. Set minimum to 0.5 ACU with a keep-warm ping if P95 latency is critical.

### 3. Session Cache: ElastiCache Redis (cluster mode disabled)

**Why:** Sub-millisecond AgentState serialization/deserialization between Chainlit message events. Redis is simpler than DynamoDB for this TTL-based use case.

**Trade-off:** Session data loss if both primary and replica fail simultaneously (unlikely). Acceptable because sessions can be rebuilt from the conversation history in Aurora.

### 4. Object Storage: Amazon S3 (3 buckets)

- `policy-docs`: versioned, event-triggered re-ingestion Lambda
- `tts-audio`: 7-day lifecycle expiry, presigned URLs
- `access-audit-logs`: Object Lock WORM, Glacier after 90 days

## Consequences

- Phase 1 → Phase 2 migration requires re-embedding all policy chunks from ChromaDB → OpenSearch.
- JSONL conversation logs must be migrated to Aurora `conversation_history` table.
- All DB credentials stored in Secrets Manager; no environment variable credentials.

## Review Trigger

Revisit OpenSearch Serverless vs. provisioned after 3 months of production traffic data.
