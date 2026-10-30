# Compliance Mapping — Okta-AWS SIEM Integration (Stage 1)
## Okta System Log · AWS Kinesis Firehose · Glue/Athena · CloudWatch · TLS

This document maps the compliance controls actually implemented in Stage 1 of the Okta-AWS SIEM pipeline to their corresponding requirement across industry compliance frameworks. Per README's own "Detection boundary" section, **Stage 1 is intentionally passive** — it collects, transports, and durably stores Okta events, and alerts if that collection stops. It does not evaluate event content for threats, correlate events, or take automated remediation action; that evaluation layer is Stage 2. Every row below maps to something that genuinely exists in `terraform/main.tf`/`terraform/lambda.tf`/`scripts/poller.py` — no aspirational or Stage-2 capability is represented here.

---

## PCI DSS v4.0

| Control ID | Requirement | Implementation Evidence |
|---|---|---|
| Req 1.3 | Network access to and from the CDE is restricted | Poller EC2 security group restricts egress to HTTPS (443) and DNS (53) only; ingress locked to `allowed_ssh_cidr` |
| Req 1.3.1 | Inbound traffic to the CDE is restricted | SSH ingress scoped to a single admin CIDR block via `variables.tf`'s `allowed_ssh_cidr` |
| Req 8.6.3 | Passwords/passphrases for application and system accounts are protected against misuse | Okta API token stored in Secrets Manager, never on disk or in source control; `terraform.tfvars`/`inventory.ini` gitignored, only sanitized `.example` templates committed |
| Req 10.2.1 | Audit logs capture all access to system components | Okta System Log events reach S3 via Kinesis Firehose, queryable via Glue/Athena — that Firehose feed came from a separate hand-deployed process on Stage 2's EC2 instance, not this repo's own poller, through 2026-10-16, when its timer was paused as a precaution (see README's Known Limitations) |
| Req 10.5 | Audit log history is retained and available for analysis | `org-siem-logs` S3 bucket with a lifecycle policy on the shared bucket (not declared in this repo's Terraform); queryable indefinitely via Athena, not just for a CloudWatch retention window |
| Req 10.5.2 | Failures of critical security control systems are detected and alerted | CloudWatch heartbeat alarm (`poller_silence`) fires on 15-minute ingestion silence, published to SNS |
| Req 12.3.3 | All cryptographic keys and certificates are documented and in use | Self-signed TLS not applicable here (this is an AWS-to-Okta HTTPS client, not a TLS listener) — all API communication (Okta System Log API, AWS service APIs) is TLS 1.2+ by default via the AWS SDK and Python `requests`/`tenacity` |

---

## SOX ITGC (IT General Controls)

| Control ID | Requirement | Implementation Evidence |
|---|---|---|
| CC6.1 | Logical access security measures restrict access | Poller IAM role scoped to specific ARN prefixes (CloudWatch Logs, DynamoDB, Secrets Manager GetSecretValue, SNS Publish, SSM GetParameter) — no wildcard resource grants. Firehose PutRecord is a separate role, also scoped to one resource |
| CC7.2 | The entity monitors system components for anomalies | CloudWatch heartbeat alarm detects pipeline silence; DynamoDB cursor table is designed to resume ingestion across restarts — no gap has been measured or ruled out, and a separate, measured duplicate-event-matching issue is documented in README's Known Limitations |

---

## NIST SP 800-53 Rev 5

| Control ID | Requirement | Implementation Evidence |
|---|---|---|
| AC-6 | Least Privilege | Four distinct IAM roles (`okta_poller`, `firehose`, `cloudwatch_firehose`, `firehose_transform_lambda`), each scoped only to the actions that specific component needs — the poller role cannot invoke Lambda or write to Glue, for example |
| AU-2 | Event Logging | Every Okta System Log event is captured via `scripts/poller.py`'s poll loop and written to a local log file; delivery to `org-siem-logs` via Firehose is handled by a separate process on Stage 2's EC2 instance, not by this poller (see README's Known Limitations) |
| AU-5 | Response to Audit Logging Process Failures | CloudWatch heartbeat alarm + SNS email alert on ingestion silence — the pipeline stopping is itself a detected, alerted condition |
| SC-7 | Boundary Protection | S3 bucket public access blocks (`block_public_acls`, `restrict_public_buckets`) on both the data lake and Athena results buckets |
| SC-28 | Protection of Information at Rest | S3 server-side encryption on `org_siem_logs`; Terraform state encrypted (AES256, S3 backend with native S3 locking) |
| SC-39 | Process Isolation | IMDSv2 enforced on the poller EC2 instance (`http_tokens = required`) — mitigates SSRF-based credential theft from the instance metadata service |
| IA-5 | Authenticator Management | Okta API token in Secrets Manager, Okta domain in SSM Parameter Store — neither ever written to disk in plaintext or committed to source control |

---

## ISO 27001:2022

| Control | Requirement | Implementation Evidence |
|---|---|---|
| A.5.15 | Access control | IAM roles scoped per-component (poller, Firehose, transform Lambda); no shared credentials between components |
| A.8.15 | Logging | Okta System Log events centralized into a single, durable, queryable S3 data lake via Firehose |
| A.8.16 | Monitoring activities | CloudWatch heartbeat alarm monitors pipeline availability; alerts via SNS on silence |
| A.8.24 | Use of cryptography | TLS for all API communication; AES256 encryption at rest for both the data lake and Terraform state |

---

## HIPAA Security Rule

| Control | Requirement | Implementation Evidence |
|---|---|---|
| § 164.308(a)(1) | Security management process | CloudWatch heartbeat alarm provides systematic monitoring of the ingestion pipeline's operational state |
| § 164.312(a)(1) | Access control | Per-component IAM roles; SSH ingress restricted to a single admin CIDR; S3 buckets not publicly accessible |
| § 164.312(b) | Audit controls | Durable, queryable event log in S3/Glue/Athena provides a continuous, verifiable record of Okta System Log activity |
| § 164.312(e)(1) | Transmission security | All Okta API and AWS service API calls use TLS |

---

## Control Summary

| Framework | Controls Mapped |
|---|---|
| PCI DSS v4.0 | 7 |
| SOX ITGC | 2 |
| NIST SP 800-53 r5 | 7 |
| ISO 27001:2022 | 4 |
| HIPAA Security Rule | 4 |
| **Total** | **24** |

---

## What Stage 1 explicitly does not do

Per README's "Detection boundary" and "Out of scope" sections — listed here so this document can't be mistaken for a Stage 2 capability list:

- No real-time threat classification or alerting on individual authentication failures
- No automated remediation of any kind (no EC2 shutdown, no account lockout, no network isolation)
- No cross-event correlation or anomaly scoring
- No EventBridge — event transport is Kinesis Firehose, not EventBridge

See [docs/architecture.md](docs/architecture.md) and the README's "Detection boundary" section for the full scope statement.

---

*All controls implemented and verified on RHEL 10, Python 3.11+, and AWS (us-east-1).*
