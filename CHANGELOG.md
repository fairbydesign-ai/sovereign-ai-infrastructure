# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow semantic versioning
once software is released.

## Unreleased

## 0.1.0 - Developer Preview - 2026-12-07

First software release. A self-hostable reference application for one bounded, synthetic AI-agent workflow.
Not production software. Written for this repository; it contains no code, data or results from
Evidence Lab 002.

### Added
- `sovereign_ai/`: standard-library Python 3.11+ application with no third-party runtime dependencies.
  - Typed, validated action proposals. Agents may set only `action`, `target`, `params` and `rationale`;
    approval, policy, identity and decision fields are rejected and recorded.
  - Deterministic, fail-closed, deny-by-default policy gate (ALLOW / BLOCK / ESCALATE) with stable reason codes.
  - Human approval records bound to the exact action, run, agent and policy version: single use, expiring,
    revocable, rejectable, only by named (fictional) approvers.
  - Stop and restart control for new actions.
  - Bounded synthetic executor (sandbox files only).
  - Transactional SQLite store with a SHA-256 hash-chained evidence log; no action runs if its evidence cannot
    be written; outcome reconciliation after a crash.
  - Export bundles (JSONL, CSV, JSON, manifest), a standalone verifier, trusted checkpoints, timeline
    reconstruction and a tampering demonstration.
  - Two deterministic simulated agents and an optional, experimental local-model adapter (Ollama, loopback only).
  - Declared and discovered dependency inventory.
  - Local web application: no JavaScript, no external assets, loopback only, CSRF tokens, Host-header checks,
    strict Content-Security-Policy.
  - CLI: `serve`, `demo`, `export`, `checkpoint`, `verify`, `reconstruct`, `inventory`.
- Automated tests (unit, integration, HTTP security, CLI, benchmark) and a GitHub Actions workflow
  (tests on Linux, Windows and macOS, lint, secret scanning, container smoke test) with actions pinned to commit SHAs.
- FairByDesign Sovereignty Benchmark - Preview Dataset 001: 31 synthetic control-conformance cases, schema,
  dataset card (CC BY 4.0), runner and a recorded run.
- Optional Dockerfile (base image pinned by digest, non-root, read-only) and Compose file (loopback only).
- Documentation: quickstart, preview threat model, control traceability matrix, pilot guide and pilot
  feedback issue template; Developer Preview section and diagram in the reference architecture (now v0.2);
  genuine screenshots of the running application.

### Changed
- README: what works today, quickstart, scope and limitations.
- ROADMAP: statuses updated with evidence; acceptance criteria and target dates added.
- Research traceability: links to the preview implementation.

### Tested
- Windows 11, Python 3.11.9 and 3.14.4: all tests, the benchmark (31/31) and the headless demo passed.
- Docker (python:3.11.9-slim-bookworm): build, health check, UI and demo passed.
- Headless demo with every network connection blocked: zero connection attempts.
- Optional Ollama adapter: smoke-tested once, by the maintainer, with one local model. The run completed
  through the gate and the evidence verified. This is not an evaluation of the model.

## Initial foundations - 2026-12-07

### Added
- Initial repository: README, governance, security policy, contributing guide, code of conduct, roadmap and citation file.
- Sovereign AI Control Framework, Public Edition v1.1 (released 13 Aug 2026, CC BY 4.0): Markdown and PDF.
- Sovereign AI Starter Toolkit (CC BY 4.0).
- Proposed reference architecture v0.1 (design only, no implementation).
- Research traceability page linking framework domains to Evidence Lab work.
- Issue templates (bug, feature, research proposal, reproduction report) and a pull request template.
