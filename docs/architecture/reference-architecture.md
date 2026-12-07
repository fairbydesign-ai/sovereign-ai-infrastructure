<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Reference architecture (proposed)

**Status: proposed design, version 0.2, December 2026.** The first part of this document describes the
target architecture the project intends to build; it is unchanged from version 0.1 apart from status labels.
The section [Developer Preview architecture (v0.1.0)](#developer-preview-architecture-v010) describes what
is actually implemented in this repository today. None of it is production-ready.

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

"Experimental" refers to research code in the Evidence Lab 002 rig, which is private until the study is
published. The Developer Preview (below) does **not** use that code: it is an independent implementation
written from this document and the public framework. If rig components are ever adopted, it will be after
publication, with the research owner's approval and a separate integrity and licence review.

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

## Developer Preview architecture (v0.1.0)

Implemented in [`sovereign_ai/`](../../sovereign_ai/): standard-library Python 3.11+, SQLite, no third-party
packages, no external services in the default configuration.

```mermaid
flowchart LR
  subgraph Untrusted["Untrusted: agent output"]
    A["Agent adapter<br/>simulated fixtures or<br/>optional local Ollama"]
  end
  subgraph Server["Trusted: local server process (loopback only)"]
    V["Proposal validation<br/>agent may set only action,<br/>target, params, rationale"]
    G["Policy gate (pure function)<br/>ALLOW / BLOCK / ESCALATE<br/>deny by default, fail closed"]
    H["Approval records<br/>bound to action hash, run,<br/>agent, policy version; single use"]
    S["Stop control"]
    X["Bounded executor<br/>sandbox files only"]
    L[("Evidence store<br/>SQLite, hash chain,<br/>same transaction as state")]
  end
  subgraph Humans["People (fictional, unauthenticated roles)"]
    U["Operator / approver<br/>via local web UI (CSRF, Host check)"]
  end
  subgraph Outside["Outside the store"]
    C["Trusted checkpoint<br/>(kept elsewhere)"]
    B["Export bundle<br/>JSONL, CSV, JSON, manifest"]
    VR["Standalone verifier"]
  end
  A -->|raw proposal| V --> G
  S --> G
  H --> G
  G -->|ALLOW only| X
  U -->|approve / reject / revoke| H
  U -->|stop / restart| S
  V & G & H & S & X --> L
  L --> B --> VR
  C --> VR
```

Trust boundaries: agent output is untrusted and can only propose. Decisions, approvals and evidence are
made by the server process. People interact only through the loopback web UI or the CLI. Integrity of the
exported evidence is checked outside the server, against a checkpoint kept outside the store.

### Component status in the preview

| # | Component (target) | Preview implementation | Status | Gaps against the target |
|---|---|---|---|---|
| 1 | Tool middleware | `Engine.submit` / `Engine.next_step`: every proposal from an adapter goes through validation and the gate | Implemented (preview) | Not integrated with real agent frameworks or tool protocols (for example MCP) |
| 2 | Runtime policy gate | `policy.decide`, JSON policy with rule ids and stable reason codes | Implemented (preview) | One policy, five actions, no policy-authoring tools |
| 3 | Approval tokens | Server-side single-use approval records bound to the action hash (run, agent, action, target, params) and policy version | Implemented (preview) as server records, **not** signed tokens | No cryptographic tokens; no key management |
| 4 | Evidence log | SQLite table with canonical JSON records, sequence numbers and SHA-256 hash links; same transaction as each state change | Implemented (preview) | No external anchoring; retention policy not implemented |
| 5 | Reconstruction and validation | `verify.py` (standalone) and `reconstruct` | Implemented (preview) | Reconstruction time is measured, not yet reported as M-F2 |
| 6 | Human authorisation service | Approve, reject and revoke in the local UI by named fictional approvers | Partly (single machine) | No authentication, no multi-user identity, no notifications |
| 7 | Stop / override control | Installation-wide stop for new actions, recorded | Implemented (preview) | No rollback; time-to-stop not measured |
| 8 | Model and provider registry | Approved adapter registry; switching records the change | Partly | No detection of changes made outside the app; no model-weight hashes for fixtures |
| 9 | Dependency map | Declared and discovered inventory | Partly | Not an SBOM; no vendor-control analysis |
| 10 | Identity and access layer | Fictional roles checked by id | Not implemented (placeholder roles) | Real identities, least privilege, revocation time |
| 11 | Measurement and monitoring | Benchmark metrics computed offline | Partly | No live measurement or alerts |
| 12 | Export and exit kit | Export bundle in open formats with manifest and verifier | Implemented (preview) | No import or migration path into another system yet |
| 13 | Assurance reports | [Control traceability](../assurance/control-traceability.md) | Partly (manual) | No generated scorecards |

### Crash consistency

State changes and their evidence commit in one SQLite transaction (WAL, `synchronous=FULL`). An allowed
action's side effect happens only after `execution.authorized` is committed; its outcome is recorded in a
second transaction. A crash between the two leaves an authorised action without an outcome. At the next
start, `Engine.reconcile` records a `recovery.reconciled` event with what it finds in the sandbox, and the
verifier reports any authorised action that still has no outcome.
