# 09 — CI/CD Deployment Architecture Diagram

## Purpose

Documents the pipeline from developer commit to production ECS Fargate deployment, including image building, scanning, staging promotion, and rollback.

## Diagram

```mermaid
flowchart LR
    Dev["👤 Developer"] --> GitHub["GitHub\nmain branch"]

    GitHub --> CP["AWS CodePipeline"]

    subgraph Pipeline["CodePipeline Stages"]
        Source["Source Stage\nGitHub webhook"]
        Build["Build Stage\nCodeBuild\n• Run pytest\n• Build 7 Docker images\n• ECR push\n• ECR image scan"]
        DeployStg["Deploy Staging\nCodeBuild\n• ecs update-service\n• wait for stable"]
        SmokeTest["Smoke Tests\nCodeBuild\n• curl /health each service\n• run integration test suite"]
        Approval["Manual Approval\n(optional for hotfix bypass)"]
        DeployProd["Deploy Production\nCodeBuild\n• Blue/Green deploy via\n  CodeDeploy + ECS"]
        PostDeploy["Post-Deploy\n• Verify CloudWatch alarms\n• Notify Slack"]
    end

    CP --> Source --> Build --> DeployStg --> SmokeTest --> Approval --> DeployProd --> PostDeploy

    subgraph ECR["Amazon ECR (7 repos)"]
        ECR1["internal-policy-chainlit"]
        ECR2["internal-policy-mcp-knowledge"]
        ECR3["internal-policy-mcp-employee"]
        ECR4["internal-policy-mcp-ticket"]
        ECR5["internal-policy-mcp-approval"]
        ECR6["internal-policy-mcp-notify"]
        ECR7["internal-policy-mcp-admin"]
    end

    Build -->|"push tagged images"| ECR
    ECR --> DeployStg
    ECR --> DeployProd

    DeployProd --> ECSBlue["ECS Fargate\nBlue (current)"]
    DeployProd --> ECSGreen["ECS Fargate\nGreen (new)"]
    ECSBlue -. "CodeDeploy traffic shift" .-> ECSGreen
```

## Dockerfile Strategy

| Service | Base Image | Notes |
|---|---|---|
| chainlit-app | `python:3.11-slim` | Multi-stage; TTS layer separate (adds ~4 GB for torch+transformers) |
| mcp-knowledge | `python:3.11-slim` | Copy `src/mcp_servers/knowledge` + `data/` |
| mcp-employee | `python:3.11-slim` | Lightweight; only OpenAI + mcp deps |
| mcp-ticket | `python:3.11-slim` | Lightweight |
| mcp-approval | `python:3.11-slim` | Lightweight |
| mcp-notify | `python:3.11-slim` | Lightweight |
| mcp-admin | `python:3.11-slim` | Copy `data/` for policy ingest |

> **Gap**: No `Dockerfile` exists for the Chainlit app yet. Creating it is the first IaC action required.

## Environment Promotion

```mermaid
flowchart LR
    Dev["Dev\nDocker Compose\nlocal laptop"] -->|"PR merge to main"| Staging
    Staging["Staging\nECS Fargate\nscaled-down (1 task/service)\nshared Aurora"] -->|"manual approval"| Prod
    Prod["Production\nECS Fargate\nMulti-AZ\n2+ tasks/service\ndedicated Aurora"]
```

## ECS Task Definitions

| Service | CPU | Memory | Min Tasks | Max Tasks |
|---|---|---|---|---|
| chainlit-app | 2048 (2 vCPU) | 8192 MB (8 GB — TTS model) | 2 | 10 |
| mcp-knowledge | 512 | 1024 MB | 1 | 3 |
| mcp-employee | 256 | 512 MB | 1 | 3 |
| mcp-ticket | 256 | 512 MB | 1 | 3 |
| mcp-approval | 256 | 512 MB | 1 | 3 |
| mcp-notify | 256 | 512 MB | 1 | 3 |
| mcp-admin | 512 | 1024 MB | 1 | 2 |

> **Note**: Chainlit requires 8 GB because the TTS `facebook/mms-tts-eng` model (torch + transformers) loads ~4 GB. If TTS is disabled, 2–4 GB is sufficient.

## AWS Services Used

CodePipeline, CodeBuild, CodeDeploy (Blue/Green for ECS), ECR (with image scanning), ECS Fargate, S3 (pipeline artifact bucket), IAM (pipeline role), CloudWatch (alarm for failed deploy notification).

## Assumptions

- GitHub is the source; CodeStar Connections provides the GitHub integration.
- ECR image scan on push; pipeline gate blocks deployment if HIGH or CRITICAL vulnerabilities are found.
- Blue/Green deployment gives zero-downtime deploys with 10-minute traffic shift and automated rollback if health checks fail.

## Risks / Open Questions

- Chainlit TTS Docker image will be ~6 GB; ECR push and ECS pull times will be long. Consider pre-baking into a base layer image updated weekly.
- If TTS is disabled in production, the task memory can be halved — confirm with product.

## Production Recommendations

- Use ECR lifecycle policies to retain only the last 10 images per repository.
- Set CodeDeploy hook to run smoke tests before completing Blue/Green traffic shift.
- Store CodeBuild logs in CloudWatch Logs for debugging failed pipelines.
- Tag all deployed images with the Git commit SHA for traceability.
