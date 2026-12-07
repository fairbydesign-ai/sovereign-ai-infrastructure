# FairByDesign
## Sovereign AI Infrastructure
### AI you can own, control and prove.

**Status: Developer Preview v0.1.0 (December 2026).** This repository holds the published FairByDesign
Sovereign AI Control Framework and a first **working, self-hostable reference application**: a bounded
AI-agent workflow in which every action passes a policy gate, consequential actions wait for a named human,
a stop control halts new actions, and everything is written to tamper-evident evidence you can export and
verify on your own. It uses synthetic data, runs on one computer, and is **not production software**. Read
[What works today](#what-works-today) and [Scope and limitations](#scope-and-limitations) before relying on it.

![The run page: allowed, blocked and held actions, with a pending approval](docs/screenshots/02-run-approval-pending.png)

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

## What works today

**Quickstart** (Python 3.11 or newer, nothing else to install, no account, no internet after cloning):

```
git clone https://github.com/fairbydesign-ai/sovereign-ai-infrastructure.git
cd sovereign-ai-infrastructure
python -m sovereign_ai serve
```

Open http://127.0.0.1:8765, choose **Start demo workflow** and click **Next agent step**. In about five
minutes you will see:

1. a read-only action and a draft **allowed** by policy,
2. a release **held** until a named (fictional) approver approves that exact action, then run once,
3. a deletion and an external message **blocked**,
4. the **evidence timeline**, an **export bundle**, the **standalone verifier** passing, and a
   **tampering demonstration** showing what the hash chain does and does not detect.

No browser? `python -m sovereign_ai demo` runs the same workflow headless, exports the evidence and
verifies it. Full instructions, Docker and troubleshooting: [docs/deployment/quickstart.md](docs/deployment/quickstart.md).

Each capability is labelled **Implemented (preview)** (works in this repository today, tested, not
production-hardened), **Experimental** (exists but not released or not tested) or **Planned**.

| Capability | Status | Where |
|---|---|---|
| Sovereign AI Control Framework v1.1 and Starter Toolkit (documents) | Implemented | [`docs/framework/`](docs/framework/) |
| Typed, validated action proposals; the agent cannot set approval, policy or identity fields | Implemented (preview) | [`sovereign_ai/proposal.py`](sovereign_ai/proposal.py) |
| Deterministic, fail-closed, deny-by-default policy gate (ALLOW / BLOCK / ESCALATE, stable reason codes) | Implemented (preview) | [`sovereign_ai/policy.py`](sovereign_ai/policy.py), [`config/policy.json`](sovereign_ai/config/policy.json) |
| Human approval bound to the exact action, run, agent and policy version; single use; expiry, revocation, rejection | Implemented (preview), local single-machine roles only | [`sovereign_ai/engine.py`](sovereign_ai/engine.py) |
| Stop and restart control for new actions, recorded | Implemented (preview) | `Engine.stop` / `Engine.restart` |
| Bounded synthetic executor (sandbox files only; no shell, network or arbitrary paths) | Implemented (preview) | [`sovereign_ai/executor.py`](sovereign_ai/executor.py) |
| Transactional, hash-chained evidence; no action if evidence cannot be written; crash reconciliation | Implemented (preview) | [`sovereign_ai/store.py`](sovereign_ai/store.py) |
| Export bundle (JSONL, CSV, JSON, manifest) and **standalone verifier** with trusted checkpoints | Implemented (preview) | [`sovereign_ai/exporter.py`](sovereign_ai/exporter.py), [`sovereign_ai/verify.py`](sovereign_ai/verify.py) |
| Agent adapters: two deterministic **simulated agents**, switchable with evidence retained | Implemented (preview) | [`sovereign_ai/adapters.py`](sovereign_ai/adapters.py) |
| Optional local-model adapter (Ollama, loopback only) | Experimental: smoke-tested once with one model; not part of the automated tests | same |
| Declared and discovered dependency inventory | Implemented (preview), not a full SBOM | `/dependencies` page, `python -m sovereign_ai inventory` |
| Local web application (no JavaScript, no external assets, loopback only, CSRF and Host checks) | Implemented (preview) | [`sovereign_ai/web.py`](sovereign_ai/web.py) |
| Sovereignty Benchmark: Preview Dataset 001 (31 synthetic cases) | Implemented (preview) | [`benchmarks/`](benchmarks/) |
| Agent Control Gate research rig (FairByDesign Evidence Lab 002) | Experimental, in a **separate private repository** until publication (planned February 2027); no published results | `fairbydesign-ai/lab-002-agent-control-gate` |
| Multi-user identity, hardened deployment, real agent-framework integrations, measurement dashboards, assurance reports | Planned | [ROADMAP.md](ROADMAP.md) |

The preview is a **new, independent implementation** written for this repository from the public
framework and architecture. It contains no code, prompts, data or results from the Evidence Lab 002 study.

### Tests and benchmark

```
python -m unittest discover -s tests -t .      # gate, approvals, stop, evidence, HTTP security, CLI, benchmark
python benchmarks/run_benchmark.py             # 31 synthetic cases, machine-readable results
```

The recorded benchmark run is in [`benchmarks/dataset-001/results/`](benchmarks/dataset-001/results/), with its
[dataset card](benchmarks/dataset-001/CARD.md). It tests the controls with deterministic simulated agents.
It is **not** an evaluation of any AI model.

### Scope and limitations

- **Synthetic, single-machine demo.** One fictional workflow, five actions, one policy. Do not connect it to
  real systems or put real or personal data into it.
- **Roles are not authenticated.** Anyone using the browser session can act as any listed fictional person.
  The approval logic is real; identity separation between people is not provided.
- **Evidence is tamper-evident, not tamper-proof.** Truncation or a full rewrite of the log is detectable
  only against a checkpoint you keep somewhere the attacker cannot reach.
- **The stop control** blocks new actions in this installation. It is not a universal kill switch and
  does not roll back actions that already ran.
- **Simulated agents are not models.** Results with them say nothing about any AI model's behaviour.
- **Not independently audited**, not a certification, not production-grade. See the
  [threat model](docs/threat-models/preview.md) for residual risks.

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

The document keeps the full target design and adds the
[Developer Preview architecture](docs/architecture/reference-architecture.md#developer-preview-architecture-v010):
what is implemented today, with a data-flow and trust-boundary diagram and component-by-component status.

## Installation

See [docs/deployment/quickstart.md](docs/deployment/quickstart.md): plain Python (tested on Windows 11 with
Python 3.11 and 3.14; Linux and macOS through CI), or the optional Docker/Compose path. Minimum resources:
any machine that runs Python 3.11 and a few megabytes of disk for code and data; no GPU.

## Assurance and traceability

- [Control traceability](docs/assurance/control-traceability.md): framework measure, code, test, evidence and status.
- [Threat model for the preview](docs/threat-models/preview.md).
- [Pilot guide](docs/community/pilot-guide.md): how to try the preview safely and send feedback.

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

There is not yet an established contributor community, and there are no external users or pilots so far.
FairByDesign currently maintains the project.
Contributions are welcome, especially:

- independent review of the framework and the architecture,
- research proposals and independent reproduction attempts,
- threat-model reviews,
- documentation and accessibility improvements,
- trying the preview and reporting what worked and what did not ([pilot guide](docs/community/pilot-guide.md)).

See [CONTRIBUTING.md](CONTRIBUTING.md), [GOVERNANCE.md](GOVERNANCE.md) and the
[Code of Conduct](CODE_OF_CONDUCT.md). Report security issues privately, following [SECURITY.md](SECURITY.md).

## Roadmap

See [ROADMAP.md](ROADMAP.md). It has twelve milestones, from consolidating the repository and research
through to long-term maintenance.

## Licensing

- **Software**: [Apache License 2.0](LICENSE).
- **Documentation and research text**, including the Sovereign AI Control Framework, the Starter Toolkit and the benchmark dataset and card: [Creative Commons Attribution 4.0 International](LICENSE-docs.md).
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
- Sovereign AI Control Framework: https://fairbydesign.org/sovereign-ai-control-framework/
- FairByDesign Evidence Lab: https://fairbydesign.org/evidence-lab/
- Citation: [CITATION.cff](CITATION.cff)
