# ADR-002: Networking and VPC Strategy

**Status:** Accepted  
**Date:** 2026-05-08  
**Deciders:** Architecture Team

## Context

All services must be isolated from public internet except the ALB. The custom OpenAI gateway and HuggingFace model download require controlled outbound internet access. AWS service traffic (Secrets Manager, CloudWatch, ECR, S3) should not traverse NAT.

## Decision

- **Single VPC** with public/private/data subnet tiers across 2 AZs.
- **ALB** in public subnets; all ECS tasks and data stores in private subnets.
- **Two NAT Gateways** (one per AZ) for HA outbound internet access.
- **VPC Interface Endpoints** for Secrets Manager, CloudWatch Logs, ECR API, ECR DKR.
- **VPC Gateway Endpoint** for S3 (free).

## Consequences

- NAT Gateway data processing fees apply for traffic to `aiportalapi.stu-platform.live` and initial HuggingFace model downloads.
- VPC endpoints reduce NAT costs for AWS service calls significantly.
- All database and cache tiers are unreachable from the internet.

## Review Trigger

If HRIS/TMS/AMS systems are moved on-premises or to a different AWS account, add Direct Connect or Transit Gateway.
