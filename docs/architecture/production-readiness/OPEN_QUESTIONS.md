# Open Questions

These questions must be answered before the architecture is finalized for production deployment.

| ID | Question | Impact | Owner | Status |
|---|---|---|---|---|
| Q01 | Is `aiportalapi.stu-platform.live` a shared gateway or per-team? Who owns the API key and rate limits? | High — determines key rotation and quota management strategy | Product / Platform Team | Open |
| Q02 | Will TTS be enabled in production? What are the response latency SLAs? | High — determines Chainlit ECS task memory (2 GB vs 8 GB) and cost | Product Owner | Open |
| Q03 | Identity Provider: Okta or AWS Cognito? Is Okta already licensed and integrated? | High — blocks authentication implementation | IT / Security | Open |
| Q04 | Which AWS region? Is there a data residency requirement (employee PII)? | High — determines region selection and cross-region replication strategy | Legal / Compliance | Open |
| Q05 | Are HRIS, TMS, AMS, and Notification systems accessible within the VPC or over public internet? | High — determines VPC peering, Direct Connect, or NAT routing for external APIs | Integration / IT | Open |
| Q06 | What is the target RTO/RPO for the production deployment? Is single-region sufficient or is cross-region DR required? | High — determines backup strategy and DR infrastructure cost | Product Owner / SRE | Open |
| Q07 | Is policy document ingestion a scheduled batch job, an event-driven webhook from the CMS, or a manual admin action? | Medium — determines ingestion pipeline design | HR Admin / IT | Open |
| Q08 | What is the expected number of concurrent users and daily active users? | Medium — determines ECS Auto Scaling limits and OpenSearch OCU sizing | Product Owner | Open |
| Q09 | Does the Okta JWT `employee_id` claim match the HRIS employee ID field exactly? | High — a mismatch means the wrong employee data is served | HRIS Integration Team | Open |
| Q10 | What is the data retention requirement for conversation history? | Medium — determines Aurora table lifecycle policy and compliance scope | Legal / Compliance | Open |
| Q11 | Are there any compliance certifications required (SOC 2, ISO 27001, GDPR)? | High — may require additional controls (encryption, audit trails, data subject requests) | Legal / Security | Open |
| Q12 | Should the admin console (mcp-admin) be accessible to all employees or restricted to a specific role? | Medium — determines ALB routing rules and Okta group claim mapping | Product Owner | Open |
