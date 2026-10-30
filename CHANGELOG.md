# Changelog

All notable changes to this project will be documented in this file.

## [Unreleased]

### Added
- Regulatory Framework Alignment matrix to main README mapping architecture to NIST SP 800-53 r5, PCI DSS v4.0, and SOC 2 TSC.

### Changed
- `allowed_ssh_cidr` now has a validation block: it must be a single IPv4 address in /32 form, and a wider CIDR fails at plan time.
- Terraform state backend moved from S3 + DynamoDB locking to native S3 locking (`use_lockfile`), and the DynamoDB lock table dropped (d4997ca). The 1.0.0 entries below that mention DynamoDB locking describe the original release, not the current backend.

### Fixed
- Doc-only accuracy pass across README.md, docs/architecture.md, and COMPLIANCE.md: corrected the data-path diagrams (the poller was shown calling Firehose directly; it doesn't), the IAM least-privilege claim (re-derived the actual wildcard exception from all Terraform policies), the Known Limitations poller entry (stale venv-path claim), Stage 2 status references, the Terraform version prerequisite, the Verification section's commands, and the Repository Structure tree.

## [1.0.0] - 2026-06-13

### Added
- Okta System Log API poller (`scripts/poller.py`)
- AWS infrastructure via Terraform (EC2, IAM, S3, DynamoDB, CloudWatch, Firehose, Glue, Athena, SNS, Lambda)
- Terraform remote state backend (S3 + DynamoDB lock)
- Kinesis Firehose Lambda transformation for CloudWatch envelope unwrapping
- Ansible role for idempotent provisioning and deployment
- CloudWatch Agent configuration for log shipping
- systemd service with auto-restart on failure
- Secrets Manager integration for Okta API token
- SSM Parameter Store for Okta domain config
- DynamoDB cursor for stateful polling across restarts
- CloudWatch heartbeat alarm via SNS on 15-minute silence threshold
- `.gitignore` covering tfvars, state files, pem keys, and live inventory
- `terraform.tfvars.example` and `inventory.ini.example` safe templates
- `docs/architecture.md` full pipeline and component documentation

### Fixed
- Pagination infinite loop — poller continued requesting empty pages indefinitely; fixed by only following Okta `rel="next"` link header when `page_events > 0`
- Secret key mismatch — poller looked for `api_token` key; Secrets Manager stored value under `okta_token`; poller updated to match
- CloudWatch envelope format — Firehose delivering raw CloudWatch Logs subscription filter records to S3; Athena unable to parse; resolved by adding Lambda transformation to unwrap gzip/base64 envelope before S3 delivery
- Pre-Lambda S3 files causing Athena `HIVE_CURSOR_ERROR` — old envelope-format files moved to `source=okta-archive/` prefix; partition now contains clean JSON only
- Firehose `processing_configuration` perpetual Terraform drift — AWS provider returning auto-injected parameters (`NumberOfRetries`, `RoleArn`) not declared in HCL; resolved with `lifecycle { ignore_changes }` block
- CloudWatch Agent config idempotency — Ansible template task reporting `changed` every run because `amazon-cloudwatch-agent-ctl` rewrites config to `.d/` subdirectory after apply; fixed by diffing against `.d/` path before applying
- `okta-poller` systemd service idempotency — `state: started` reporting changed every Ansible run; fixed with `changed_when` conditional on `ActiveState`
- IPv6 connection timeout on Terraform init — `registry.terraform.io` resolving to IPv6 addresses unreachable on VM; resolved by disabling IPv6 via `sysctl`
- Glue catalog `columns` single-line HCL syntax rejected by AWS provider; reformatted to multi-line block syntax

### Security
- IMDSv2 enforced on EC2 instance — `http_tokens = required` blocks IMDSv1 SSRF attack surface
- Security group egress restricted to HTTPS (443) and DNS (53) only — no unrestricted outbound
- SSH ingress locked to admin CIDR — `allowed_ssh_cidr` variable enforces `/32` scope
- S3 public access blocked on all buckets — `block_public_acls`, `restrict_public_buckets` enabled
- Terraform state encrypted at rest — AES256 on S3 backend with DynamoDB locking
- EC2 root volume encrypted — gp3, AES256
- IAM poller role scoped to specific ARN prefixes — no wildcard resource grants (the one wildcard-scoped grant in the stack is the Firehose-transform Lambda's own CloudWatch Logs actions, on a separate role)
- Firehose IAM role `lambda:InvokeFunction` scoped to specific function ARN — not `*`
- Okta API token rotated during development — old token revoked in Okta console post-rotation
- EC2 key pair rotated — `okta-siem-key` replaced with `your-key-name`; old public key removed from `authorized_keys`
- No credentials in source control — `terraform.tfvars` and `inventory.ini` gitignored; only sanitized example files committed
