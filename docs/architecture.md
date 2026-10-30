# Architecture

## Data Pipeline

[Okta Identity Engine]
│ (HTTPS GET /api/v1/logs)
▼
[RHEL 10 Poller Engine (non-EC2 host)]
│ (Stateful DynamoDB Cursor Sync / 60s Interval)
▼
[Local Secure Disk Storage] (/opt/okta-poller/logs/okta-events.log)
│ (Tailed continuously by CloudWatch Unified Agent)
▼
[Amazon CloudWatch Logs Group] (/okta/siem)
│ (Subscription Filter Stream Forwarding)
▼
[Amazon Kinesis Data Firehose] (okta-siem-firehose)
│ (Inline Serverless Runtime Invocations)
▼
[AWS Lambda Envelope Unwrapper] (Python 3.12 Gzip/Base64 Unpacker)
│ (Normalized Struct Delivery)
▼
[Amazon S3 Cold Data Lake] (Hive-Partitioned: source/year/month/day/)
│ (Automated Partition Projection Mapping)
▼
[AWS Glue Data Catalog Schema] (okta_siem_db.okta_siem_logs)
│ (Serverless SQL Direct Analytics Queries)
▼
[Amazon Athena Workgroup] (Analytical Query Reporting Engine)

**Status note (as currently deployed):** this is the designed path. The CloudWatch Unified
Agent is not installed on the current host, so only the first step is live today —
`scripts/poller.py` writes to the local log file and nothing currently tails it onward.

## Components

### Poller (scripts/poller.py)
- Fetches Okta API token from Secrets Manager at startup
- Reads Okta domain from SSM Parameter Store
- Persists poll cursor in DynamoDB — designed to survive restarts without re-processing; measured operation shows the same events matched repeatedly regardless of restarts, not yet fixed (see README's Known Limitations)
- Handles Okta pagination and rate limiting (429 + Retry-After)
- Retries transient Secrets Manager and SSM failures with exponential backoff via tenacity; Okta HTTP errors are logged and retried on the next 60s cycle

### Infrastructure (terraform/)
- EC2 t3.micro — RHEL 10, IMDSv2 enforced, encrypted gp3 root volume — declared in Terraform, never applied; the poller actually runs on a non-EC2 host (see README's Known Limitations)
- IAM role + instance profile — least privilege, scoped to required resources
- Kinesis Firehose — 1MB / 60s buffer, Lambda transformation declared in this repo's Terraform, not deployed: as of 2026-10-16 the account has no transform Lambda and Firehose processing is disabled (see Stage 2's Known Limitations); this repo's Terraform has never been applied
- Lambda — Python 3.12, unwraps CloudWatch Logs subscription filter envelope
- Glue Catalog — partition projection enabled, no crawler required
- CloudWatch Alarm — fires SNS alert if no logs written in 15 minutes

### Automation (ansible/)
- Single role: `okta-poller`
- Designed to be idempotent — safe to run repeatedly; a second run reporting `0 changed` hasn't been exercised against the live host in this pass
- Handles: directory structure, CloudWatch Agent, Python venv, poller deployment, systemd service
- Triggered on `poller.py` change: restarts the service automatically

## Security Controls
- Secrets Manager — no hardcoded credentials anywhere
- IMDSv2 enforced — prevents SSRF attacks against instance metadata
- Security group — SSH ingress restricted to admin CIDR; egress limited to HTTPS (443) and DNS (53)
- S3 — public access blocked, AES256 encryption; versioning enabled on the data lake bucket
- Terraform state — encrypted at rest, native S3 locking (`use_lockfile`) prevents concurrent applies — no separate DynamoDB lock table

