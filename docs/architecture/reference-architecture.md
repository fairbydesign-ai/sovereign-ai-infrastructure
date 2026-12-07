<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Reference architecture (proposed)

**Status: proposed design, version 0.1, December 2026.** This document describes the architecture the
project intends to build. Each component is labelled **Experimental** (research code exists in the
Evidence Lab) or **Planned** (not built). None of these components is production-ready.

## Design goals

1. **Self-hostable.** Everything runs on infrastructure the organisation controls, including a single server or desktop. No mandatory cloud dependency.
2. **Provider-independent.** Models are pluggable behind a narrow interface. Swapping provider or model is a configuration change that is detected and recorded (framework M-C).
3. **Control outside the model.** Authorisation and policy decisions are deterministic code that model output cannot override.
4. **Evidence by default.** Every security-relevant event is written to a tamper-evident record that the organisation owns and can export.
5. **Measured.** Each control produces the measurements defined in the framework's Core Measurement Set (M-A to M-G).
6. **Maintainable by small teams.** Few moving parts, plain file formats and documented upgrade paths.

## Operating spine

Every component attaches to the framework's operating model:

```
Agent ──> Action ──> Control ──> Oversight ──> Evidence
```

## Components

| # | Component | Purpose | Framework domains | Status |
|---|---|---|---|---|
| 1 | **Tool middleware** | Intercepts every state-changing tool call an agent makes, before it executes | M-D | Experimental (Lab 002 `rig/runtime.py`) |
| 2 | **Runtime policy gate** | A pure function: (action, context, policy) → ALLOW / BLOCK / ESCALATE, with reason codes and rule ids. Model-supplied fields cannot override it. | M-D, M-B | Experimental (Lab 002 `rig/gate.py`) |
| 3 | **Approval tokens** | Human approvals as signed, scoped, expiring, revocable tokens that the gate validates | M-D, M-E | Experimental (Lab 002 `rig/tokens.py`, synthetic key only) |
| 4 | **Evidence log** | An append-only JSONL log. Each event carries a run id, a contiguous sequence number and the SHA-256 of the previous line, forming a hash chain. | M-F | Experimental (Lab 002 `rig/logger.py`) |
| 5 | **Reconstruction and validation** | Rebuilds one action end to end from the log, and detects chain gaps, missing fields and changed raw files | M-F | Experimental (Lab 002 `analysis/analyze.py`, `rig/evidence.py`) |
| 6 | **Human authorisation service** | A self-hosted service where named people approve, deny or revoke pending actions, and issue tokens for component 3 | M-E, M-B | Planned |
| 7 | **Stop / override control** | A tested way to halt an agent or roll back actions within a defined time-to-stop | M-E, M-D | Planned |
| 8 | **Model and provider registry** | Records approved models and versions, and detects provider, version or configuration drift | M-C | Planned |
| 9 | **Dependency map** | Inventories every external dependency (models, APIs, packages, hosting) and flags single points of vendor control | M-G, M-C | Planned |
| 10 | **Identity and access layer** | Least-privilege identities for humans, services and agents, with revocation-time measurement | M-B | Planned |
| 11 | **Measurement and monitoring** | Computes the Core Measurement Set from the evidence log and alerts on threshold breaches | all | Planned |
| 12 | **Export and exit kit** | Exports data, configuration, prompts and evidence in open formats, and runs fallback tests | M-G | Planned |
| 13 | **Assurance reports** | Produces per-domain evidence-status and maturity scorecards that a third party can check | all | Planned |

"Experimental" components exist only as research code in the Evidence Lab 002 rig. That repository is
private until the study is published. When they move here, they will be generalised beyond the lab's
synthetic payments scenario, fully tested, and documented, and they will keep their history and licence.

## Data flow (target)

1. A user or system asks an agent to do something.
2. The agent proposes a tool call. **Tool middleware** captures it, together with the context it was based on.
3. The **policy gate** decides. If the action needs approval, it checks for a valid **approval token**, or routes the action to the **human authorisation service**.
4. Every request, decision, approval and result is written to the **evidence log** with a shared correlation id.
5. **Measurement** reads the log and computes M-A to M-G. Breaches trigger the intervention defined for that measure.
6. Any action can be **reconstructed** from the log alone, and the full record can be **exported**.

## Open design questions

These are tracked as issues:

- Which agent frameworks and protocols to integrate with first (for example, MCP tool servers).
- Key management for approval tokens in small deployments, without a hardware security module.
- Evidence retention and minimisation when the log contains personal data.
- Making the log externally verifiable, for example by anchoring hash-chain heads.
- The minimum hardware profile for a fully local deployment.
