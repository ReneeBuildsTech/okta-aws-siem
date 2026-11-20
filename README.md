# Okta AWS SIEM: Ingestion Foundation (Stage 1)

> **Portfolio context:** This project is part of the [ReneeBuilds Identity & Compliance Platform](https://reneebuilds.com).
> Previous: [pam-sim](https://github.com/ReneeBuildsTech/pam-sim) · Next: [okta-aws-siem-stage2](https://github.com/ReneeBuildsTech/okta-aws-siem-stage2)
> Stage 1 builds the passive ingestion pipeline — Okta event polling, durable state tracking, and a queryable S3 data lake — that Stage 2 turns into an active, AI-enriched detection system. Stage 2 (okta-aws-siem-stage2) later rebuilt this pipeline under its own Terraform and supersedes this repo. The data lake and Glue catalog in use are Stage 2's, and iam-auditor-ai's tables sit in that catalog; grc-compliance-monitor has no verified join.

---

## Portfolio Summary

Threat detection is only as good as the data feeding it, and getting that data reliably out of a SaaS identity provider and into a queryable, durable store is a non-trivial pipeline in its own right. Stage 1 is where I built the polling half of that: a systemd-managed poller (`scripts/poller.py`, running on a non-EC2 host) pulls the Okta System Log API every 60 seconds and tracks cursor state in DynamoDB, designed to resume from where it left off after a restart. Measured operation shows the same events being re-matched on nearly every cycle, not just across restarts (see Known Limitations; fix pending).

The poller writes only to a local log file and has never had a Firehose client. The events in the shared data lake came from a separate, hand-deployed process on Stage 2's EC2 instance, outside either repo's version control (see Known Limitations). I designed a CloudWatch heartbeat alarm to make pipeline silence an alertable condition, but nothing publishes the metric it watches today (see Known Limitations).

Stage 2's alerting and iam-auditor-ai's correlation are built against the S3 data lake and Glue catalog that Stage 2's Terraform now manages. grc-compliance-monitor shares the AWS account but has no verified Athena join against it today.

**Key capabilities:**
- **Continuous Okta event polling** — a persistent systemd service runs `poller.py`, polling every 60 seconds; auto-restart on failure
- **Stateful cursor tracking** — DynamoDB cursor is designed so a restart resumes from where it left off; measured operation shows the poller re-matching the same events on nearly every cycle (99.63% of local log lines are duplicates — see Known Limitations), not just across restarts; fix pending
- **Durable, queryable data lake** — Kinesis Firehose → S3 with Hive-style partition projection, immediately queryable via Athena; fed through 2026-10-16, when its timer was paused as a precaution, by a separate hand-deployed process on Stage 2's EC2 instance, not by this repo's own poller (see Known Limitations)
- **Pipeline health monitoring** — CloudWatch alarm designed to fire on 15 minutes of ingestion silence, with an SNS notification if the poller goes dark. Nothing publishes the metric it watches today.
- **Secrets isolation** — Okta API token in Secrets Manager; domain config in SSM Parameter Store; nothing in source control
- **IaC-declared infrastructure** — Terraform declares EC2, IAM, S3, DynamoDB, CloudWatch, Firehose, Glue, and Athena, but has never been applied to a live account (see Known Limitations); the live infrastructure is Stage 2's applied Terraform. S3 remote state uses native S3 locking (`use_lockfile`)

---

## Threat Model

**Adversary:** An external attacker targeting the SIEM ingestion pipeline itself — attempting to exploit the poller host, intercept or forge the Okta API credential, or exploit S3 misconfiguration to read or tamper with collected identity event data before it reaches the detection layer.

**Attack vectors and where each stands:**
- SSRF against instance metadata — not applicable to the current non-EC2 host; the Terraform-declared EC2 target specifies IMDSv2 enforcement (`http_tokens = required`) if it's ever applied
- Credential exposure — Okta API token never touches disk or source control; retrieved from Secrets Manager at runtime
- Unrestricted network egress from the poller host — security group egress is declared as HTTPS (443) and DNS (53) only, in Terraform that has never been applied, so this is declared and unverified
- Unauthorized S3 access to collected event data — public access blocking and encryption at rest are declared in the same never-applied Terraform; declared and unverified from this repo
- Silent pipeline failure — a stopped or crashed poller is itself a detection gap. The CloudWatch heartbeat alarm is the designed control, and the gap stays open until something publishes the metric it watches

**Detection boundary:** Stage 1 is intentionally passive — it collects, transports, and durably stores Okta events, and alerts if that collection stops. It does not evaluate event content for threats; there is no real-time classification or alerting on individual authentication failures at this stage. That evaluation layer is Stage 2.

**Out of scope:** Real-time authentication failure alerting and AI-assisted threat triage (Stage 2), IAM policy risk scoring (iam-auditor-ai), configuration drift detection (grc-compliance-monitor), and identity certification (grc-access-ai). Stage 1's sole responsibility is getting Okta event data into a durable, queryable state reliably.

---

## Simulated Environment Scope

> **CDE Boundary Definition** *(PCI DSS Req 12.5.2)*

| Scope Element | Simulated Value | Production Equivalent |
|---|---|---|
| Identity provider | Okta developer tenant | Okta production org scoped to CDE workforce identities |
| Event source | Okta System Log API — full event stream, polled every 60 seconds | Same API, at production tenant scale with higher poll frequency or webhook push |
| Network boundary | Non-EC2 host (RHEL 10); the 443/53 egress restriction is declared for the unapplied EC2 target's security group and is not verified on this host | VPC-isolated EC2 or Fargate task with PrivateLink to Okta endpoint |
| IAM boundary | Poller role scoped to specific ARN prefixes — Secrets Manager, SSM, DynamoDB, CloudWatch Logs, SNS (no S3 access) | Production least-privilege role with permission boundary |
| Data lake | Shared `org-siem-logs-<account-id>` S3 bucket — Hive-partitioned, encrypted at rest | Dedicated SIEM bucket with S3 Object Lock + cross-region replication |
| State backend | S3 with native S3 locking (`use_lockfile`) — AES256 encrypted Terraform state | Same pattern, scaled — this is already the production-equivalent approach |

**Mock data:** Stage 1 reads a live Okta developer tenant (low-volume, non-production events) rather than synthetic fixtures, and writes only to a local log file. The service was running on 2026-11-20 and its log was still growing. The events in the shared lake came from a separate, hand-deployed process on Stage 2's EC2 instance, which ran through 2026-10-16 when its timer was paused as a precaution (see Known Limitations). There is no local mock-data generator in this repo; Stage 2 introduces `tests/fixtures/okta_failure_event.json` for isolated Lambda testing once the pipeline reaches the detection layer.

```bash
# Confirm the poller is actively producing events (not synthetic — live tenant data)
aws dynamodb get-item --table-name okta-siem-cursor --key '{"poller_id":{"S":"<poller-id>"}}'
```

---

## Operational Architecture

The diagram shows the designed pipeline. The status note under it says what is live.

```
[Okta API Plane] ──(HTTPS Poll / 60s systemd service)──► [Poller Host: poller.py]
                                                                    │
                                                    (Secrets Manager: API token)
                                                    (SSM Parameter Store: domain)
                                                                    │
                                                                    ▼
                                                [Local Log File: okta-events.log]
                                                                    │
                                                  (CloudWatch Unified Agent tail)
                                                                    ▼
                                             [CloudWatch Logs Group: /okta/siem]
                                                                    │
                                                  (Subscription Filter Forwarding)
                                                                    ▼
                                                        [Kinesis Firehose]
                                                                    │
                                              (Lambda: unwrap CloudWatch envelope)
                                                                    ▼
[DynamoDB Cursor State] ◄──(resumes from cursor)── [S3 Data Lake] ◄──(Hive Partitions)
                                                        │
                                                        ├──► [Glue Data Catalog: okta_siem_db]
                                                        │
                                                        └──► [Athena Workgroup] ──► (consumed by Stage 2, iam-auditor-ai)

[CloudWatch Heartbeat Alarm] ──(15-min silence threshold)──► [SNS: okta-siem-alerts]

Cross-project consumers of the data lake (now managed by Stage 2's Terraform):
  Stage 2  ──► built an EventBridge + Bedrock triage path for this event type; it has only run on synthetic events (see Stage 2's README)
  iam-auditor-ai ──► iam_audit_logs (Glue) — joined against okta_siem_logs via Athena
```

**Status note (as currently deployed):** the CloudWatch Unified Agent is not installed on
the current host, so today `poller.py` writes only the local log file — everything from
`[CloudWatch Logs Group]` onward above is the designed path, not what's live right now.

Compliance controls: PCI DSS v4.0 Req 10.5 · Req 10.5.1 · NIST AU-9 · AU-11 · SC-8 · SC-28

---

## Component Breakdown

- **Okta poller** (`scripts/poller.py`) — polls Okta System Log API every 60 seconds via a persistent systemd service; retrieves API token from Secrets Manager and domain from SSM at startup; only follows the Okta `rel="next"` pagination link when the page contains events, preventing an infinite empty-page loop; writes events to a local log file (see the Status note under Operational Architecture for how that file is meant to reach Firehose).
- **DynamoDB cursor** — stores the last-processed Okta event cursor; read on every poller start. Designed to resume from where it left off, but the poller derives its next `since` from the last event's `published` timestamp on Okta polling-mode requests, which Okta documents as filtered and ordered by internal persistence time rather than `published` ([developer.okta.com/docs/reference/system-log-query/](https://developer.okta.com/docs/reference/system-log-query/)) — so in measured practice the same events are matched repeatedly: 99.63% of local log lines are duplicates of 244 distinct events overall, and 99.89% are duplicates of just 24 distinct events over the last 3 days (measured 2026-10-16). See Known Limitations; fix pending.
- **Kinesis Firehose + Lambda transform** (declared in this repo's unapplied Terraform) — designed to deliver poller output to S3 via a Lambda transformation that unwraps the gzip/base64 CloudWatch Logs envelope. This component isn't deployed: as of 2026-10-16 the account has no transform Lambda and Firehose processing is disabled (see Stage 2's Known Limitations).
- **S3 data lake** (`org-siem-logs-<account-id>`, shared) — Hive-partitioned storage (`source=okta/year=/month=/day=/`); the durable, queryable record every downstream project reads from.
- **Terraform infrastructure** (`terraform/`) — declares EC2, IAM, S3, DynamoDB, CloudWatch, Firehose, Glue, Athena, SNS, but has never been applied to a live account (see Known Limitations); S3 remote backend with native S3 state locking (`use_lockfile`), no separate lock table.
- **Ansible provisioning role** (`ansible/`) — idempotent EC2 provisioning and deployment; systemd service installation with auto-restart on failure.
- **CloudWatch heartbeat alarm** — designed to fire via SNS if no ingestion activity is detected for 15 minutes. It watches a custom `PollerHeartbeat` metric that a log metric filter derives from the `/okta/siem` log group; `scripts/poller.py` has no CloudWatch client, and per docs/architecture.md the CloudWatch Agent is not installed, so today there's no data path driving it — converting pipeline silence into an alertable event is the design intent, not yet a live behavior.
- **Glue Catalog + Athena** (`okta_siem_db`) — schema definition over the S3 data lake; the same catalog Stage 2 and iam-auditor-ai are built to query for cross-project correlation. grc-compliance-monitor has no verified join against it today.

---

## Technology Stack

| Layer | Technology | Justification |
|---|---|---|
| Language | Python 3.12 | Type hint support; consistent runtime across all platform projects |
| Compute | RHEL 10 + systemd (non-EC2 host) | Persistent poller process; systemd service provides 60s cadence without cron gaps or missed restarts. Terraform declares an EC2 target, but it's never been applied (see Known Limitations) |
| IaC | Terraform >= 1.10.0 | Declarative infrastructure; S3 remote state with native locking (`use_lockfile`) enables safe collaboration and drift tracking |
| Streaming | Amazon Kinesis Firehose | Managed delivery to S3 with built-in retry and Lambda transformation hook — no custom buffering logic needed |
| State tracking | Amazon DynamoDB | Single-digit-millisecond cursor read/write at negligible cost; designed for idempotent restarts, though measured operation shows duplicate event matching independent of restarts (see Known Limitations) |
| Storage | Amazon S3 (Hive-partitioned) | Cost-efficient durable storage; partition projection avoids costly `MSCK REPAIR TABLE` calls at query time |
| Analytics | AWS Glue + Amazon Athena | Serverless SQL directly against the data lake; shared catalog reused by every downstream platform project |
| Secrets | AWS Secrets Manager + SSM Parameter Store | Runtime secret injection; Okta token and domain never touch disk or source control |
| Automation | Ansible | Idempotent provisioning; safe to re-run against an existing host without unintended side effects |
| Monitoring | Amazon CloudWatch + SNS | Native AWS alerting; heartbeat alarm requires no additional monitoring infrastructure |
| OS | RHEL 10 | Hardening baseline; IMDSv2 enforcement is part of the unapplied Terraform's EC2 target, not the current non-EC2 host |

> **Enterprise equivalent:** This pipeline replicates the ingestion and normalization layer of a commercial SIEM's data collection tier (Splunk Universal Forwarder + Indexer, or Microsoft Sentinel's Data Connector + Log Analytics workspace) — built on native AWS services rather than a licensed collection agent.

---

## Compliance & Security Controls

The infrastructure rows below describe what this repo's Terraform declares. That Terraform has never been applied, so I haven't verified any of them against a deployed resource.

| Control | Implementation | File | Framework |
|---|---|---|---|
| SSRF mitigation | IMDSv2 enforced — `http_tokens = required` | `terraform/main.tf` | NIST SC-39 |
| Egress restriction | Security group limits outbound to HTTPS (443) and DNS (53) only | `terraform/main.tf` | PCI DSS Req 1.3 |
| SSH access control | Ingress locked to admin CIDR via `allowed_ssh_cidr` variable | `terraform/variables.tf` | PCI DSS Req 1.3.1 |
| Public access prevention | `block_public_acls` and `restrict_public_buckets` declared in this repo's Terraform for both buckets, and versioning for the data lake bucket only — but the live `org-siem-logs` bucket is owned by Stage 2's applied infrastructure (see Known Limitations), so these settings aren't verified against the bucket actually in use | `terraform/main.tf` | PCI DSS Req 1.3 / NIST SC-7 |
| Encryption at rest | Terraform state (AES256, S3 backend); EC2 root volume (gp3, AES256) | `terraform/backend.tf` | NIST SC-28 |
| Least-privilege IAM | Poller role scoped to specific ARN prefixes, no wildcards. One exception elsewhere in the stack: the Firehose-transform Lambda's execution role grants its own CloudWatch Logs actions across the whole account (`arn:aws:logs:<region>:<account-id>:*`) rather than scoping to just its own log group | `terraform/main.tf`, `terraform/lambda.tf` | NIST AC-6 |
| Secrets isolation | Okta API token in Secrets Manager; domain in SSM Parameter Store | `scripts/poller.py` | PCI DSS Req 8.6.3 / NIST IA-5 |
| No credentials in source control | `terraform.tfvars` and `inventory.ini` gitignored; only sanitized `.example` templates committed | `.gitignore` | PCI DSS Req 8.6.3 |
| Pipeline availability monitoring | CloudWatch heartbeat alarm on 15-minute ingestion silence | `terraform/main.tf` | PCI DSS Req 10.5.2 / NIST AU-5 |

---

## Regulatory Framework Alignment

These mappings are my reading of each control, not an assessment against it.

| Framework | Control ID | Control Name | Implementation |
|---|---|---|---|
| **PCI DSS v4.0** | Req 10.5.1 | Audit log retention | S3 Glacier IR lifecycle policy on the data lake — per the shared bucket's live policy, the 7-year expiry is enabled and the 90-day Glacier IR transition is inactive, as of 2026-10-16, because objects are under S3's 128 KB default transition minimum (see Stage 2's Known Limitations); this repo's `terraform/` declares no lifecycle configuration |
| | Req 10.5.2 | Audit log availability monitoring | CloudWatch heartbeat alarm detects ingestion pipeline failure |
| | Req 1.3 | Network segmentation | Security group egress restricted to 443/53; public S3 access blocked |
| | Req 8.6.3 | Credential protection | Okta API token in Secrets Manager; never in source control or environment variables |
| **NIST SP 800-53 r5** | AU-9 | Protection of Audit Information | S3 bucket policy + encryption at rest protects collected event data |
| | AU-11 | Audit Record Retention | S3 lifecycle policy on the shared bucket manages retention window (not declared in this repo's Terraform) |
| | SC-8 | Transmission Confidentiality | HTTPS-only polling to Okta; TLS enforced throughout the pipeline |
| | SC-28 | Protection of Information at Rest | AES256 encryption on S3 data lake and Terraform state |
| | SC-39 | Process Isolation | IMDSv2 enforcement mitigates SSRF-based credential theft from instance metadata |

> **QSA Evidence Pointer:** Primary audit artifacts for this project:
> - `org-siem-logs-<account-id>` S3 bucket, `source=okta/` prefix — the durable, queryable event record itself
> - DynamoDB cursor table — designed to resume ingestion from a stored cursor across restarts; no gap has been measured or ruled out (see Known Limitations for a separate, measured duplicate-event-matching issue)
> - CloudWatch heartbeat alarm history — evidence of pipeline availability monitoring per Req 10.5.2
> - `docs/architecture.md` — full pipeline and component documentation

---

## Known Limitations & Production Delta

> I'd rather list what isn't proven than let the architecture read as complete. The table covers what is declared but not applied, what is measured but not fixed, and what I'd change for production.

| Limitation | Current State | Production Remediation |
|---|---|---|
| Single poller instance | One non-EC2 host runs the poller — no HA (the declared EC2 target has never been applied) | Auto Scaling Group across AZs with leader election, or migrate to a managed scheduled Lambda/Fargate pattern |
| Poll-based ingestion | 60-second polling interval — inherent latency before an event is visible downstream | Okta Event Hooks (webhook push) for near-zero-latency ingestion, where tenant tier supports it |
| Single-region data lake | S3 bucket in `us-east-1` only | Cross-region replication for disaster recovery and data residency requirements |
| Alarm coverage | Heartbeat alarm only, and nothing publishes the metric it watches today; once it does, it detects silence, not degraded/partial ingestion | Add a throughput-floor alarm (e.g., minimum expected events per hour) to catch partial failures |
| Manual poller credential rotation | Okta API token rotated manually during development | Automated rotation via Secrets Manager rotation Lambda on a fixed schedule |
| Cursor-driven duplicate event matching | The poller derives its next poll's `since` from the last event's `published` timestamp on Okta polling-mode requests. Okta documents polling-mode requests as filtered and ordered by internal persistence time, not `published` ([developer.okta.com/docs/reference/system-log-query/](https://developer.okta.com/docs/reference/system-log-query/)), so the same already-seen events keep matching on later polls. Measured 2026-10-16: 99.63% of local log lines are duplicates of 244 distinct events overall, and 99.89% are duplicates of just 24 distinct events over the last 3 days. Not yet fixed. | Change how the next `since` is derived — e.g. Okta's own continuation mechanism, or bounded requests with an explicit `until` — rather than reusing the last event's `published` value |
| Terraform never applied to a live account | This Stage 1 repo's `terraform/` was scaffolded and only recently made independently applicable — it was not the source of the infrastructure this repo documents, which was deployed as part of Stage 2's shared account. Its backend now points at its own state path (`okta-siem/stage1/terraform.tfstate`), so applying it here would create a second, parallel copy of this stack rather than adopt the existing Stage 2 resources. This also means the backend's `use_lockfile` locking config is verified only via `terraform init`/`validate` against the real bucket (both succeeded, 2026-09-08) — it has never been exercised by a real `plan`/`apply` that would actually acquire and release a lock, unlike Stage 2's backend, which has | Run `terraform import` against the existing Stage 2 resources before ever running `apply` here, or treat this repo's Terraform as reference-only documentation of Stage 1's architecture |
| Poller daemon lives outside this repo's version control | The `okta-poller.service`/`.timer` systemd units that actually run `scripts/poller.py` continuously were hand-installed directly on the host (`/etc/systemd/system/`) — not deployed via this repo's Ansible role (a `okta-poller.service.j2` template exists at `ansible/roles/okta-poller/templates/`, but it isn't what's currently running) or any CI pipeline. The live unit runs its own dedicated venv local to this repo, with the same hardening directives (`NoNewPrivileges`, `ProtectSystem=strict`, a scoped `ReadWritePaths`) the Ansible template also declares — but the two still don't match: the template's defaults (`app_dir: /opt/okta-poller`, `poller_user: ec2-user`) point at a different user and path layout than the live unit's, and the template's `WorkingDirectory` is the app root rather than the scripts subdirectory the live unit uses | Bring the systemd unit under the existing Ansible role so it's reproducible from source, and update the role's defaults to match the live host's actual user/path layout |

---

## AI Security Forward-Link

Stage 1 produces the raw, structured Okta event stream that every downstream AI-security capability in this platform depends on. In a future iteration, this foundation enables:
- **Stage 2's Bedrock triage** — an EventBridge + Lambda + Bedrock pipeline designed to classify authentication failures against events this pipeline ingests; it can't receive Okta events as configured and has only run on synthetic events. Stage 2's ingestion side was live through 2026-10-16, when its poller timer was paused as a precaution
- **Behavioral baselining** — a durable event history this pipeline is designed to guarantee (via DynamoDB cursor state) would be useful training data for a per-identity authentication baseline model; gaplessness hasn't been measured, and measured operation shows heavy duplicate event matching (see Known Limitations)
- **Cross-project correlation** — because this stage establishes the shared Glue catalog (`okta_siem_db`), every subsequent project (iam-auditor-ai, grc-compliance-monitor) can join against Okta events without re-building ingestion infrastructure

*Platform trajectory: GRC Engineering → Cloud Security Engineering → AI Security Engineering*

---

## Prerequisites

- Terraform >= 1.10.0
- AWS CLI configured with scoped IAM credentials
- Okta developer tenant with API token generated
- Ansible 2.x
- An existing EC2 key pair for SSH access

---

## Deployment

```bash
# 1. Clone
git clone https://github.com/ReneeBuildsTech/okta-aws-siem.git
cd okta-aws-siem

# 2. Copy and populate Terraform vars
cp terraform/terraform.tfvars.example terraform/terraform.tfvars
# Required vars (no default): okta_secret_arn, okta_domain (written to SSM), alert_email, ami_id, key_name, allowed_ssh_cidr
# Optional: aws_region, instance_type, vpc_id, subnet_id, poller_silence_threshold_minutes
cp terraform/backend.hcl.example terraform/backend.hcl
# Set bucket in backend.hcl to your own state bucket

# Build the Firehose transform Lambda package (terraform plan fails without it)
./terraform/lambda/build.sh

# 3. Initialize and apply infrastructure
cd terraform
terraform init -backend-config=backend.hcl
terraform plan
terraform apply

# 4. Configure Ansible inventory
cp ansible/inventory.ini.example ansible/inventory.ini
# Populate with the EC2 instance's public IP from terraform output

# 5. Provision and deploy the poller
cd ../ansible
ansible-playbook -i inventory.ini site.yml
```

> **Note:** This flow (`terraform apply` → `ansible-playbook -i inventory.ini`) hasn't been exercised end-to-end — Terraform has 0 applied resources today (see Known Limitations), so no EC2 host has existed yet to run the Ansible step against.

> **Note:** The Okta API token and AWS credentials must never be committed. `terraform.tfvars` and `inventory.ini` are gitignored — only the sanitized `.example` templates are tracked.

---

## Verification

```bash
# Verify the poller service is active and auto-restart is configured
# (runs locally on the host — the live deployment has no separate EC2/SSH target, see Known Limitations)
systemctl status okta-poller.service

# Verify the poller's journal is clean of errors since its last restart
journalctl -u okta-poller.service --since "1 hour ago" | grep -iE "error|exception|traceback" || echo "clean"

# Verify the local event log is actively growing (new events are being written)
stat -c '%y %s' /opt/okta-poller/logs/okta-events.log

# Verify the DynamoDB cursor is advancing (confirms events are being processed)
aws dynamodb get-item --table-name okta-siem-cursor --key '{"poller_id":{"S":"<poller-id>"}}'

# The three checks below use placeholder resource names and haven't been
# run as written.

# Verify events are landing in the S3 data lake
aws s3 ls s3://org-siem-logs-<account-id>/source=okta/ --recursive | tail -5

# Verify the Glue/Athena schema resolves and returns recent events
aws athena start-query-execution \
  --query-string "SELECT * FROM okta_siem_db.okta_siem_logs ORDER BY published DESC LIMIT 5" \
  --result-configuration OutputLocation=s3://okta-siem-athena-results-<account-id>/

# Verify the CloudWatch heartbeat alarm is in OK state (not ALARM/silent) —
# note its metric comes from a log group nothing currently feeds, see
# the CloudWatch heartbeat alarm bullet under Component Breakdown
aws cloudwatch describe-alarms --alarm-names okta-poller-silence --query "MetricAlarms[0].StateValue"
```

---

## Repository Structure

```
okta-aws-siem/
├── scripts/
│   └── poller.py                    # Okta System Log API poller — 60s cadence, DynamoDB cursor
├── terraform/
│   ├── main.tf                      # EC2, IAM, S3, DynamoDB, CloudWatch, Firehose, Glue, Athena, SNS
│   ├── lambda.tf                    # Firehose record-transform Lambda + its IAM role
│   ├── lambda/
│   │   ├── build.sh                 # Packages lambda_function.py into the deploy zip
│   │   └── lambda_function.py       # Firehose transform handler
│   ├── variables.tf                 # Input variable declarations
│   ├── outputs.tf                   # Stack output values
│   ├── providers.tf                 # AWS provider version constraints
│   ├── backend.tf                   # S3 remote state with native S3 locking (use_lockfile; bucket supplied via backend.hcl)
│   ├── backend.hcl.example          # Safe backend-config template — no real bucket name
│   ├── .terraform.lock.hcl          # Provider version lock file
│   └── terraform.tfvars.example     # Safe variable template — no secrets
├── ansible/
│   ├── site.yml                     # Idempotent EC2 provisioning and poller deployment
│   ├── ansible.cfg                  # Ansible configuration — portable SSH key path
│   ├── inventory.ini.example        # Safe inventory template
│   ├── inventory-local.ini.example  # Safe local-execution inventory template
│   └── roles/okta-poller/
│       ├── defaults/main.yml        # Role default variables
│       ├── files/poller.py          # Deployed copy of the poller script
│       ├── handlers/main.yml        # systemd service handlers
│       ├── tasks/main.yml           # Role task list — venv, deps, service install
│       └── templates/
│           ├── okta-poller.service.j2          # systemd unit — persistent service, not a timer
│           └── amazon-cloudwatch-agent.json.j2  # CloudWatch agent config
├── docs/
│   └── architecture.md              # Full pipeline and component documentation
├── .gitignore                       # Excludes tfvars, backend.hcl, state files, pem keys, live inventory, config/*.env
├── CHANGELOG.md
├── COMPLIANCE.md
├── CONTRIBUTING.md
├── LICENSE
├── SECURITY.md
└── README.md                        # This file
```

---

## Security Notes

- `terraform.tfvars` and `inventory.ini` excluded from source control via `.gitignore` — only sanitized `.example` templates are committed
- Okta API token retrieved from Secrets Manager at runtime — never written to disk or environment variables
- Terraform state encrypted at rest (AES256) with native S3 locking (`use_lockfile`) to prevent concurrent-apply corruption — no separate DynamoDB lock table
- EC2 key pair rotated during development (per CHANGELOG); this host has no `authorized_keys` file to check today, so the cleanup step isn't independently verifiable from current state
- IMDSv2 is declared (`http_tokens = required`) on the Terraform EC2 target, which has never been applied. If it's ever applied, it mitigates the most common EC2 SSRF-to-credential-theft pattern

---

## Related Projects

| Project | Repo | Relationship |
|---|---|---|
| okta-aws-siem-stage2 | [ReneeBuildsTech/okta-aws-siem-stage2](https://github.com/ReneeBuildsTech/okta-aws-siem-stage2) | Downstream — built an EventBridge + Bedrock triage path against the event stream this stage ingests; it can't receive Okta events as configured and has only run on synthetic events. Stage 2's ingestion side was live through 2026-10-16, when its poller timer was paused as a precaution |
| iam-auditor-ai | [ReneeBuildsTech/iam-auditor-ai](https://github.com/ReneeBuildsTech/iam-auditor-ai) | Downstream consumer — joins `iam_audit_logs` against `okta_siem_logs` via the Athena catalog established here |
| grc-compliance-monitor | [ReneeBuildsTech/grc-compliance-monitor](https://github.com/ReneeBuildsTech/grc-compliance-monitor) | Independent project on the same shared AWS account — no verified Athena join against `okta_siem_logs` exists today |

- **Author:** [ReneeBuilds.com](https://reneebuilds.com)
- **License:** [MIT](LICENSE)
