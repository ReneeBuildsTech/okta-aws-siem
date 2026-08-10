# Security Policy

## Scope and purpose

This repository is a **portfolio/lab project** — Stage 1 of a two-stage Okta-to-AWS SIEM pipeline demonstrating passive, durable event collection (Okta System Log → Kinesis Firehose → S3 → Glue/Athena). It is not a production system and has no SLA. See [COMPLIANCE.md](COMPLIANCE.md) for exactly what this stage does and does not do, and README's Known Limitations table for the gaps between this simulation and a production deployment.

## Supported versions

This is a single-branch lab project (`main`) with no maintained release lines. Only the current state of `main` is supported.

## Reporting a vulnerability

If you find a security issue in this repository — a real credential accidentally left in a commit, a path traversal, an injection vector in the poller, or anything else — please report it privately rather than opening a public issue:

- Open a [private GitHub security advisory](https://github.com/ReneeBuildsTech/okta-aws-siem/security/advisories/new) on this repository, or
- Contact via [reneebuilds.com/contact](https://reneebuilds.com/contact.html)

Please include: the affected file/line, a description of the impact, and reproduction steps if applicable. This is a solo-maintained portfolio project, so response times are best-effort rather than guaranteed — but every report will get a reply.

## What's out of scope for reports

Findings already tracked in README's Known Limitations & Production Delta table (e.g., single poller instance with no HA, poll-based rather than webhook-based ingestion, single-region data lake, heartbeat-only alarm coverage) are known, documented, and intentional simplifications for a lab environment — no need to report those unless you've found a way to exploit them that isn't already captured there.

## Notes for anyone deploying this repo's Terraform

This repo's `terraform/` was scaffolded independently and, as of this writing, has never been applied to a live AWS account — see README's Known Limitations table. If you apply it, it will create a **new, parallel** copy of the pipeline described here, not adopt any pre-existing infrastructure with the same resource names. Review `terraform plan` carefully before applying, and use your own `backend.hcl` (see `terraform/backend.hcl.example`) pointing at a state bucket you control.
