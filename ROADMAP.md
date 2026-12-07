# Roadmap

This roadmap is public and will change as we learn. Each milestone is tracked as a GitHub milestone
with issues. Status is reported honestly: **Done**, **In progress** or **Not started**.

| # | Milestone | Goal | Status |
|---|---|---|---|
| 1 | **Repository migration and research consolidation** | Publish the framework and governance foundations. Consolidate existing FairByDesign research and link to it, with a licence and security review of every migrated component. | In progress |
| 2 | **Reference architecture** | Turn the [proposed architecture](docs/architecture/reference-architecture.md) into a reviewed design with threat models for each component. | In progress (draft v0.1) |
| 3 | **Self-hostable infrastructure** | A minimal deployment that runs fully on infrastructure the organisation controls, with documented hardware profiles. | Not started |
| 4 | **Human authorisation** | A self-hosted authorisation service: named approvers, and signed, scoped, expiring, revocable approvals. | Not started (research prototype in Evidence Lab 002) |
| 5 | **Runtime control enforcement** | A policy gate and tool middleware that work with real agent frameworks and tool protocols. | Not started (research prototype in Evidence Lab 002) |
| 6 | **Dependency transparency** | Tooling that maps model, API, package and hosting dependencies, and flags single points of vendor control. | Not started |
| 7 | **Forensic evidence infrastructure** | A production-grade tamper-evident evidence log, retention controls, export, and end-to-end reconstruction. | Not started (research prototype in Evidence Lab 002) |
| 8 | **Independent assurance** | Per-domain evidence-status and maturity reporting that a third party can verify. | Not started |
| 9 | **Reproducible benchmarks** | Released, pre-registered benchmark packages for control claims, starting with Evidence Lab 002 when it is published. | Not started |
| 10 | **Community validation** | External review, independent reproductions, and pilots with organisations from the target beneficiary groups. | Not started |
| 11 | **Deployment documentation** | Install, operate, upgrade, back up and exit guides written for small teams. | Not started |
| 12 | **Long-term maintenance** | Release process, security update policy, dependency hygiene, succession planning and sustainable funding. | Not started |

## Next priorities

1. Finish milestone 1: licence and security review of each candidate component, and links to the Evidence Lab.
2. Review the reference architecture and write threat models (milestone 2).
3. After Evidence Lab 002 is published, decide which rig components move here, and generalise them (milestones 4, 5 and 7).
