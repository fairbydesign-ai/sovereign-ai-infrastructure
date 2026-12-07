# Roadmap

This roadmap is public and will change as we learn. Each milestone is tracked as a GitHub milestone
with issues. Status is reported honestly: **Done**, **In progress**, **Started** or **Not started**, and is
updated only with evidence that is in this repository.

| # | Milestone | Goal | Status (7 Dec 2026) |
|---|---|---|---|
| 1 | **Repository migration and research consolidation** | Publish the framework and governance foundations. Consolidate existing FairByDesign research and link to it, with a licence and security review of every migrated component. | In progress: framework, governance and the independent Developer Preview are public. Evidence Lab links follow publication |
| 2 | **Reference architecture** | Turn the [proposed architecture](docs/architecture/reference-architecture.md) into a reviewed design with threat models for each component. | In progress: architecture v0.2 with the preview's actual architecture; [preview threat model](docs/threat-models/preview.md), not yet independently reviewed |
| 3 | **Self-hostable infrastructure** | A minimal deployment that runs fully on infrastructure the organisation controls, with documented hardware profiles. | In progress: the Developer Preview runs on one computer (Python or Docker), without network access, loopback only |
| 4 | **Human authorisation** | A self-hosted authorisation service: named approvers, and signed, scoped, expiring, revocable approvals. | In progress: single-use, expiring, revocable approval records bound to the exact action (preview). No authenticated identities, no signed tokens |
| 5 | **Runtime control enforcement** | A policy gate and tool middleware that work with real agent frameworks and tool protocols. | In progress: deterministic gate for one synthetic workflow. No real agent-framework integration yet |
| 6 | **Dependency transparency** | Tooling that maps model, API, package and hosting dependencies, and flags single points of vendor control. | Started: declared and discovered inventory in the preview. Not an SBOM |
| 7 | **Forensic evidence infrastructure** | A production-grade tamper-evident evidence log, retention controls, export, and end-to-end reconstruction. | In progress: hash-chained evidence, export bundles, standalone verifier and trusted checkpoints (preview). No retention controls or external anchoring |
| 8 | **Independent assurance** | Per-domain evidence-status and maturity reporting that a third party can verify. | Started: manual [control traceability](docs/assurance/control-traceability.md) |
| 9 | **Reproducible benchmarks** | Released, pre-registered benchmark packages for control claims, starting with Evidence Lab 002 when it is published. | In progress: [Preview Dataset 001](benchmarks/dataset-001/CARD.md) (synthetic control conformance, not model evaluation). Evidence Lab 002 publication planned for February 2027 |
| 10 | **Community validation** | External review, independent reproductions, and pilots with organisations from the target beneficiary groups. | Not started: [pilot guide](docs/community/pilot-guide.md) published; no external pilots, reviews or reproductions yet |
| 11 | **Deployment documentation** | Install, operate, upgrade, back up and exit guides written for small teams. | Started: [quickstart](docs/deployment/quickstart.md) for the preview |
| 12 | **Long-term maintenance** | Release process, security update policy, dependency hygiene, succession planning and sustainable funding. | Not started: security policy, pinned CI and Dependabot exist; no succession or funding plan |

## Acceptance criteria and target dates

Dates are planning targets, not promises. They assume current resources and will move if resources change.
A milestone is **Done** only when every criterion is met and the evidence is linked from its GitHub milestone.

| # | Acceptance criteria | Target |
|---|---|---|
| 1 | Every migrated component has a recorded licence and security review; Evidence Lab 002 is linked after publication | Mar 2027 |
| 2 | A threat model per component, reviewed by at least one person outside FairByDesign; review comments resolved or recorded | Apr 2027 |
| 3 | A documented minimum hardware profile measured on real hardware; one-command install tested on Windows, Linux and macOS; tested with the network disabled | May 2027 |
| 4 | Authenticated approvers (at least two separate identities), unforgeable approvals, and revocation time measured (M-B2) | Aug 2027 |
| 5 | The gate enforced in front of at least one widely used agent framework or tool protocol, with the benchmark passing | Aug 2027 |
| 6 | A generated SBOM and a provider-dependency map that flags single points of vendor control | Nov 2027 |
| 7 | Retention controls, external anchoring of checkpoints, and a documented power-loss test | Nov 2027 |
| 8 | A generated per-domain evidence-status report that a third party has checked against an exported bundle | Feb 2028 |
| 9 | Pre-registered benchmark packages released with reproduction packages; at least one independent reproduction | Feb 2028 |
| 10 | Consent-based pilots with 2–3 organisations from the target groups, reported with denominators and permission | May 2028 |
| 11 | Install, operate, upgrade, backup and exit guides tested by someone who did not write them | May 2028 |
| 12 | Release and security-update process followed for two releases; a maintenance handover exercise carried out | May 2028 |

## Next priorities

1. Independent review of the preview threat model and architecture (issues #1, #2).
2. Minimum hardware profile and an install test on clean, offline machines (issue #5).
3. First real pilots, run safely with synthetic data (see the pilot guide), and their feedback.
4. After Evidence Lab 002 is published: decide, with the research owner's approval and a separate review,
   whether any rig components should be adopted (issues #3, #4).
