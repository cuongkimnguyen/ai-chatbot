# 03 — Network / VPC Architecture Diagram

## Purpose

Documents the VPC layout, subnet strategy, NAT routing, security group boundaries, and multi-AZ placement.

## Diagram

```mermaid
flowchart TD
    Internet["Internet"] --> IGW["Internet Gateway"]

    subgraph VPC["AWS VPC — 10.0.0.0/16"]

        subgraph PubA["Public Subnet AZ-a\n10.0.0.0/24"]
            NATA["NAT Gateway A"]
            ALBA["ALB Node A"]
        end

        subgraph PubB["Public Subnet AZ-b\n10.0.1.0/24"]
            NATB["NAT Gateway B"]
            ALBB["ALB Node B"]
        end

        subgraph AppA["Private App Subnet AZ-a\n10.0.10.0/23"]
            ChainlitA["Chainlit Task(s)"]
            MCPA["MCP Tasks AZ-a\n(8101-8106)"]
        end

        subgraph AppB["Private App Subnet AZ-b\n10.0.12.0/23"]
            ChainlitB["Chainlit Task(s)"]
            MCPB["MCP Tasks AZ-b\n(8101-8106)"]
        end

        subgraph DataA["Private Data Subnet AZ-a\n10.0.20.0/24"]
            AuroraW["Aurora Writer\n(primary)"]
            RedisP["Redis Primary"]
        end

        subgraph DataB["Private Data Subnet AZ-b\n10.0.21.0/24"]
            AuroraR["Aurora Reader\n(standby)"]
            RedisR["Redis Replica"]
        end

        VPCE_SM["VPC Endpoint\nSecrets Manager"]
        VPCE_CW["VPC Endpoint\nCloudWatch Logs"]
        VPCE_ECR["VPC Endpoint\nECR (dkr + api)"]
        VPCE_S3["VPC Gateway Endpoint\nS3"]
    end

    OpenSearch["Amazon OpenSearch\nServerless\n(managed endpoint)"]

    IGW --> ALBA
    IGW --> ALBB
    ALBA --> ChainlitA
    ALBB --> ChainlitB

    ChainlitA --> MCPA
    ChainlitB --> MCPB

    ChainlitA --> NATA
    ChainlitB --> NATB
    MCPA --> NATA
    MCPB --> NATB

    NATA --> Internet
    NATB --> Internet

    ChainlitA --> VPCE_SM
    ChainlitA --> VPCE_CW
    ChainlitA --> VPCE_ECR
    MCPA --> VPCE_S3

    MCPA --> AuroraW
    MCPB --> AuroraW
    AuroraW -. "Multi-AZ replication" .-> AuroraR

    ChainlitA --> RedisP
    RedisP -. "replication" .-> RedisR

    MCPA --> OpenSearch
    MCPB --> OpenSearch
```

## Security Groups

| Security Group | Inbound | Outbound |
|---|---|---|
| `sg-alb` | 443 from 0.0.0.0/0 | 8080 to sg-chainlit |
| `sg-chainlit` | 8080 from sg-alb | 8101-8106 to sg-mcp; 443 to sg-vpce; NAT to internet |
| `sg-mcp` | 8101-8106 from sg-chainlit | 5432 to sg-aurora; 6379 to sg-redis; 443 to OpenSearch endpoint |
| `sg-aurora` | 5432 from sg-mcp | deny all outbound |
| `sg-redis` | 6379 from sg-chainlit, sg-mcp | deny all outbound |
| `sg-vpce` | 443 from sg-chainlit, sg-mcp | deny all outbound |

## Key Design Decisions

- ALB nodes placed in **public subnets**; all application and data tiers in **private subnets**.
- **Two NAT Gateways** (one per AZ) for HA egress to the custom OpenAI gateway and HuggingFace model download.
- **VPC Interface Endpoints** for Secrets Manager, CloudWatch Logs, and ECR — eliminates NAT charges for AWS service traffic.
- **S3 Gateway Endpoint** — free; routes S3 traffic within the AWS network.
- OpenSearch Serverless uses a **VPC access policy** restricting collection access to the sg-mcp security group.

## AWS Services Used

VPC, Subnets, Internet Gateway, NAT Gateway, ALB, Security Groups, VPC Endpoints (Interface + Gateway), Route Tables.

## Assumptions

- Single AWS Region (ap-southeast-1 assumed; adjust per data residency requirements).
- Two AZs minimum; add third AZ if higher availability is required.
- CIDR ranges are illustrative; adjust to fit existing VPC CIDR allocation.

## Risks / Open Questions

- NAT Gateway costs scale with egress volume to the custom OpenAI gateway — monitor monthly data transfer.
- If enterprise systems (HRIS, TMS) are on-prem, add AWS Direct Connect or VPN and extend routing tables.

## Production Recommendations

- Enable VPC Flow Logs to S3 for security analysis and troubleshooting.
- Use AWS Network Firewall between NAT Gateway and Internet Gateway for deep packet inspection.
- Restrict NACLs to allow only required ports per subnet tier.
