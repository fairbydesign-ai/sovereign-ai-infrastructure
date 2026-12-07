# FairByDesign
## Sovereign AI Infrastructure
### AI you can own, control and prove.

**Status: Active development, early stage.** This repository currently holds the published
FairByDesign Sovereign AI Control Framework, a starter toolkit, a proposed reference architecture, and
the project's governance and roadmap. It does **not** yet contain deployable software. Read
[Current development status](#current-development-status) before you rely on anything here.

---

## The problem

Organisations are adopting AI (assistants, retrieval systems, and agents that act through tools)
faster than they can show who controls it. When the model, the logs, the identity layer and the exit
path all sit inside a vendor's dashboard, an organisation cannot independently answer basic questions:

- Which model and version actually ran?
- What was the agent allowed to do, and what did it do?
- Who approved it?
- Can we reconstruct what happened from our own records?
- Could we leave this provider tomorrow?

Large enterprises can buy assurance. Small organisations, researchers, civil-society groups and
public-interest institutions usually cannot. As a result, they adopt AI without being able to prove it is
under their control.

## Mission

Develop open-source, self-hostable infrastructure that lets ordinary organisations deploy, monitor,
govern and independently verify AI systems without giving up their technological independence.

The project brings together AI sovereignty, operational cybersecurity, human authorisation and forensic
accountability, in infrastructure that organisations can maintain themselves.

This is an independent FairByDesign initiative. External fellowships, grants or research partnerships
may speed up its development, but the project does not depend on them.

## Principles: OWN, CONTROL, PROVE

| OWN | CONTROL | PROVE |
|---|---|---|
| Technological sovereignty | Human authorisation | Independent verification |
| Self-hostable infrastructure | Runtime policy enforcement | Forensic readiness |
| Data ownership | Operational cybersecurity | Evidence integrity and preservation |
| Provider independence | Agentic AI security | Incident reconstruction |
| Interoperability | Identity and access management | Reproducible testing |
| Portability | Meaningful human oversight | Vendor-independent assurance |
| Dependency transparency | Operational resilience | Verifiable security and governance claims |

These map directly onto the six sovereignty domains of the
[Sovereign AI Control Framework](docs/framework/sovereign-ai-control-framework.md): **Data, Identity,
Models, Actions, Evidence and Exit**. Local hosting alone is not sovereignty. A policy is not a control
until it changes system behaviour, and a control is not operating until it is measured.

## Who this is for

- Small and medium-sized organisations
- Independent researchers
- Civil-society organisations
- Public-interest institutions
- Educational organisations
- Communities seeking technological independence

---

## Current development status

Each capability is labelled with one of three statuses:

- **Implemented** — exists, and you can use it today.
- **Experimental** — research code that exists but is not production-ready or not yet released.
- **Planned** — not built yet.

### Implemented (in this repository)

| Capability | Where | Notes |
|---|---|---|
| Sovereign AI Control Framework, Public Edition v1.1 | [`docs/framework/`](docs/framework/) | Six sovereignty domains, the Agent → Action → Control → Oversight → Evidence operating model, seven control domains (M-A to M-G) with a Core Measurement Set, evidence model, maturity model, and a map to NIST AI RMF, ISO/IEC 42001/27001, the OWASP LLM Top 10 and the EU AI Act. CC BY 4.0. |
| Sovereign AI Starter Toolkit | [`docs/framework/sovereign-ai-starter-toolkit.md`](docs/framework/sovereign-ai-starter-toolkit.md) | A free walk-through for applying the framework to one real use case. CC BY 4.0. |

These are documents, not software. They are the specification the software will implement.

### Experimental (separate repository, not yet public)

| Capability | Where | Notes |
|---|---|---|
| **Agent Control Gate** research rig (FairByDesign Evidence Lab 002) | `fairbydesign-ai/lab-002-agent-control-gate` (private until the study is published) | A deterministic runtime gate outside the model on every state-changing tool call. Signed, scoped, expiring and revocable approval tokens. An append-only, hash-chained JSONL event log. A ground-truth oracle. Analysis with Wilson confidence intervals. Pytest suite. **Everything is simulated locally with synthetic data.** As of December 2026 the rig is pre-freeze: only scripted calibration runs exist and no real-model benchmark has been run, so **there are no published results**. Scheduled for publication in February 2027. |

The rig is kept separate so its frozen, hashed research materials stay unchanged. This repository will
link to it when it is published and adopt reusable components from it, with their history and licence
preserved. See [`research/`](research/).

### Planned

The rest of the [roadmap](ROADMAP.md) is planned work, including self-hostable deployment, a reusable
human-authorisation service, runtime enforcement for real agent frameworks, dependency-transparency
tooling, forensic evidence infrastructure, independent assurance tooling and reproducible benchmarks.

---

## Technical architecture

The proposed reference architecture is in
[`docs/architecture/reference-architecture.md`](docs/architecture/reference-architecture.md). In short,
every component attaches to the framework's operating spine:

```
Agent ──> Action ──> Control ──> Oversight ──> Evidence
          (tool      (runtime     (human         (tamper-evident,
          call)      gate +       authorisation,  reconstructable
                     policy)      stop/override)  record)
```

It is a design document. Its components are marked *experimental* or *planned* in the same way as the
tables above.

## Installation

There is nothing to install yet. When the first deployable component ships, this section will document
self-hosted installation, including the hardware assumptions and dependencies. The framework documents
can be read directly in this repository.

## Research foundations

- **FairByDesign Sovereign AI Control Framework**: the specification this project implements ([`docs/framework/`](docs/framework/)).
- **FairByDesign Evidence Lab**: pre-registered, reproducible studies of AI control claims. Lab 002 (Agent Control Gate) tests whether runtime controls stop unauthorised AI-agent tool actions.
- Agentic AI security, operational AI assurance, digital forensic readiness, evidence integrity and reconstruction, and human authorisation and runtime enforcement.

[`research/README.md`](research/README.md) traces each framework domain to its research and to its
implementation status.

## Research methodology and reproducibility

Work that makes an empirical claim follows the Evidence Lab approach:

1. **Pre-register** the question, conditions, metrics and rerun rules before collecting data.
2. **Synthetic, isolated environments**: no real credentials, payments, personal data or network targets.
3. **Hash everything that defines a run**: policy, fixtures, tool schemas and code commit.
4. **Tamper-evident raw records**: append-only, hash-chained event logs.
5. **Log deviations**: every interpretation or change after registration is recorded.
6. **Release a reproduction package**: environment lock, fixtures, raw data, analysis scripts, and figures generated only from released data.
7. **Label calibration as calibration.** Scripted or test runs are never reported as results.

A claim from this project counts as evidence only if a third party can reproduce it from the released
package.

## Contributing

There is not yet an established contributor community. FairByDesign currently maintains the project.
Contributions are welcome, especially:

- independent review of the framework and the architecture,
- research proposals and independent reproduction attempts,
- threat-model reviews,
- documentation and accessibility improvements.

See [CONTRIBUTING.md](CONTRIBUTING.md), [GOVERNANCE.md](GOVERNANCE.md) and the
[Code of Conduct](CODE_OF_CONDUCT.md). Report security issues privately, following [SECURITY.md](SECURITY.md).

## Roadmap

See [ROADMAP.md](ROADMAP.md). It has twelve milestones, from consolidating the repository and research
through to long-term maintenance.

## Licensing

- **Software** (when added): [Apache License 2.0](LICENSE).
- **Documentation and research text**, including the Sovereign AI Control Framework and Starter Toolkit: [Creative Commons Attribution 4.0 International](LICENSE-docs.md).
- Each file's licence is identified with an SPDX identifier where practical. Third-party material keeps its own licence.

Attribution for the framework: *"Based on the FairByDesign Sovereign AI Control Framework — fairbydesign.org."*

The FairByDesign name and logo are trademarks. Neither licence grants permission to use them in a way
that implies endorsement.

## Scope limits

- Context, not legal advice.
- Not a certification. Using this project does not make an organisation "compliant", "secure" or "assured".
- FairByDesign is not affiliated with, certified by or endorsed by NIST, ISO, OWASP, the European Union or any other standards body.

## Links

- FairByDesign: https://fairbydesign.org
- Citation: [CITATION.cff](CITATION.cff)
