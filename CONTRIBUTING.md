# Contributing — Okta AWS SIEM: Ingestion Foundation (Stage 1)

This is a portfolio project maintained by a single operator. External contributions are welcome but scope is intentionally narrow.

---

## What's in scope

- Bug fixes in `scripts/poller.py`
- Terraform corrections in `terraform/main.tf`, `variables.tf`, `outputs.tf`
- Ansible playbook improvements in `ansible/`
- Documentation corrections

## What's out of scope

- Changes to AWS account identifiers, ARNs, or region configuration
- Dependency upgrades without accompanying test evidence
- New AWS service integrations not aligned with the existing ingestion pipeline
- Changes to the DynamoDB cursor schema without a corresponding migration path
- Changes to the Kinesis Firehose Lambda transformation without documented testing against a live event sample

---

## Process

1. Open an issue describing the change before submitting a PR
2. Fork the repo and create a branch from `main`
3. Keep changes minimal and focused — one concern per PR
4. Do not commit `terraform.tfvars`, `inventory.ini`, `*.pem`, or any `.tfstate` file
5. Open a pull request against `main` with a clear description of what changed and why

---

## Local Setup

```bash
git clone https://github.com/ReneeBuildsTech/okta-aws-siem.git
cd okta-aws-siem
cp terraform/terraform.tfvars.example terraform/terraform.tfvars
cp ansible/inventory.ini.example ansible/inventory.ini
cd terraform && terraform init
```

---

## Code Style

- Python: follow PEP 8; 4-space indentation; descriptive variable names
- No `print` statements in library modules — use `logging`
- All paths must use `os.path.expanduser("~")` — never hardcode usernames or absolute home paths
- Terraform: run `terraform fmt` before committing; multi-line `columns {}` blocks required (single-line syntax is rejected by the AWS provider)

---

## Author

[ReneeBuilds.com](https://reneebuilds.com) — [GitHub: ReneeBuildsTech](https://github.com/ReneeBuildsTech)
