
## Portfolio Summary


### Operational Architecture Pipeline

[Okta API Plane] ──(HTTPS Poll / 60s Loop)──> [RHEL 10 / systemd Daemon Engine]
│
(Local File I/O Writes)
▼
[CloudWatch Ingestion Engine] <──(Tail Operation)── [/opt/okta-poller/logs/okta-events.log]
│
(Subscription Filter)
▼
[Kinesis Firehose Stream] ──> [Lambda Unwrapper Transform] ──> [S3 Cold Storage Data Lake]
│
(Partition Projection)
▼
[Athena / Glue Schema Engine]


### Components
- **Okta System Log Poller** — Hardened Python 3.12 daemon polling `/api/v1/logs` every 60 seconds with stateful cursor tracking via DynamoDB, native Okta link pagination parsing, stateful rate-limit throttling (`Retry-After`), and exponential backoff.
- **Terraform IaC** — Modular declarative footprint defining 12 distinct cloud resource types across compute, storage, IAM, analytics, and security planes; utilizes an S3 remote backend with concurrent execution locking via DynamoDB.
- **Ansible Role** — Fully idempotent configuration management role enforcing baseline hardening, directory provisioning, and application deployments; guarantees a clean `0-changed` state execution profile on subsequent runs.
- **Lambda Transformation** — High-throughput serverless Python 3.12 transform function decoupling and unwrapping the base CloudWatch Logs subscription filter envelope to structure native JSON events prior to cold storage serialization.
- **Structured Data Lake** — Amazon S3 ingestion sink utilizing Hive-style schema layouts (`source/year/month/day/`). Integrated with AWS Glue Data Catalog using automated Partition Projection to optimize analytical query execution times and completely eliminate `MSCK REPAIR TABLE` orchestration.
- **Security & Observability Matrix** — CloudWatch metric filters monitoring daemon heartbeat metrics paired with an SNS topic alerting mechanism for dead-man switch alerting; configured for granular 30-day log stream retention boundaries.

### Technology Stack
| Layer | Technology |
|-------|------------|
| Language | Python 3.12 |
| IaC | Terraform >= 1.7.0, AWS Provider ~> 5.0 |
| Configuration Management | Ansible Core >= 2.16 |
| Compute | AWS EC2 t3.micro, RHEL 10, systemd |
| Secrets Engine | AWS Secrets Manager, SSM Parameter Store |
| Data Streaming | Amazon Kinesis Data Firehose |
| Serverless Compute | AWS Lambda (Python 3.12 Runtime) |
| Persistent Storage | Amazon S3 (Bucket Versioning, Private ACLs, SSE-S3 AES256) |
| Database / State | DynamoDB (Distributed Cursor Management & State Locking) |
| Catalog / Analytics | AWS Glue Data Catalog, Amazon Athena |
| Observability | CloudWatch Logs, CloudWatch Metrics, Amazon SNS |
| Source Control | Git, GitHub (Secure Enterprise Repository) |
| Environment OS | Red Hat Enterprise Linux 10 (Control Plane & Remote Node) |

### Compliance & Security Controls Demonstrated
| Control Classification | Engineering Implementation Execution |
|------------------------|------------------------------------|
| Zero-Trust Secret Isolation | API authentication strings stored natively in AWS Secrets Manager; zero plaintext keys or environment variables injected into codebase or static IaC modules. |
| Least Privilege Access (IAM) | EC2 execution profiles strictly bound to targeted resource ARNs; wildcard permissions explicitly restricted to global `logs:DescribeLogGroups` system API sweeps. |
| Cryptography at Rest | Structural data layer isolation using default AES256 server-side encryption across Amazon S3 storage sinks, AWS EBS volume allocations (`gp3`), and remote state objects. |
| Cryptography in Transit | Enforced TLS 1.3 cryptographic handshakes for all programmatic inbound Okta API queries and outbound AWS SDK requests; hard-enforced IMDSv2 configuration profiles to mitigate SSRF exploitation surfaces. |
| Edge Network Segmentation | Ingress security vectors restricted via Security Groups allowing isolated administrative SSH access from explicit CIDR gateways only; strict egress shaping limited to HTTPS (TCP/443) and DNS (UDP/53). |
| Immutable Audit Trails | Upstream operational data streams transformed, timestamped, and stored immutably inside versioned S3 buckets to guarantee chain-of-custody validity. |
| Log Lifecycle Boundaries | Cost-optimized retention parameters configured to automatically prune transient CloudWatch Logs metrics at day 30 while delegating permanent analytics persistence to the S3 bucket tier. |
| Programmatic Token Rotation | Standardized API credential rotation patterns configured via Secrets Manager API; automated decommissioning procedures verify the legacy token is programmatically revoked within the Okta administrative pane. |
| Declarative Infrastructure | Single-point-of-truth infrastructure architecture managed fully via Terraform modules, preventing console configuration drift and un-audited manual modifications. |
| Idempotent Orchestration | Ansible playbook topologies validated to execute with zero state changes on repeat evaluations, preventing environment configuration drift and ensuring repeatable node rebuilds. |
| Distributed State Integrity | Multi-user isolation and state preservation handled natively via concurrent DynamoDB locks, completely eliminating state file corruption and overwrite race conditions. |
| Active Failure Signaling | Dead-man switch alerting rules analyze log group silence; a 15-minute gap in poller event synchronization fires real-time administrative paging notifications via Amazon SNS. |

### Regulatory Framework Alignment

This operational architecture maps directly to the regulatory mandates of NIST SP 800-53 r5, PCI DSS v4.0, and SOC 2 Trust Services Criteria.

| Framework | Control / Requirement | Engineering Implementation Mapping |
| :--- | :--- | :--- |
| **NIST SP 800-53 r5** | **AU-2 (Event Logging)** | Statefully pulls continuous event streams from the Okta API via the `systemd` daemon engine. |
| | **AU-9 (Protection of Audit Info)** | Immutably commits logs to root-owned `journald` before streaming off-host to a versioned, private S3 data lake. |
| | **IA-5 (Authenticator Management)** | Mitigates static credential risks via EC2 Instance Profiles (IMDSv2) and runtime AWS Secrets Manager calls. |
| | **AC-6 (Least Privilege)** | Limits IAM execution profiles strictly to target resource ARNs with wildcard patterns explicitly denied. |
| **PCI DSS v4.0** | **Requirement 10.2.1** | Audits all access control vectors by parsing and streaming Okta authentication failures to CloudWatch. |
| | **Requirement 10.2.4** | Provides instant operational visibility into log stores using analytical Amazon Athena threat hunting models. |
| | **Requirement 10.5.1** | Secures log archive integrity against tampering via forced server-side encryption (SSE-S3 AES256). |
| **SOC 2 (TSC)** | **CC6.1 (Access Control)** | Detects malicious edge network activity via pre-staged Athena Brute Force and Impossible Travel queries. |
| | **CC6.3 (Configuration Management)** | Eradicates drift and enforces baseline hardening via declarative Terraform modules and idempotent Ansible roles. |