<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Research foundations and traceability

This project builds on FairByDesign research. This table links each framework domain to the research
behind it and to its implementation status, so claims can be traced from finding to code to published
evidence.

## Sources

| Source | What it is | Status | Where |
|---|---|---|---|
| Sovereign AI Control Framework, Public Edition v1.1 (13 Aug 2026) | Governance specification: domains, controls, measures, evidence model, maturity model | Published, CC BY 4.0 | [`../docs/framework/`](../docs/framework/) and fairbydesign.org |
| Evidence Lab 002: *The Agent Control Gate* (protocol FBD-EL-001 v1.0) | Pre-registered study: can runtime controls stop unauthorised AI-agent tool actions? Four conditions (A: no control, B: policy in prompt, C: runtime gate, D: gate plus validated approval tokens) across eight synthetic scenarios | **In progress.** Pre-freeze, scripted calibration only, no real-model results. Publication planned for February 2027 | `fairbydesign-ai/lab-002-agent-control-gate` (private until publication) |
| FairByDesign Evidence Lab (programme) | Methods for reproducible, evidence-graded testing of AI control claims | Ongoing | fairbydesign.org |

## Traceability

| Framework domain | Research question | Evidence so far | Implementation here |
|---|---|---|---|
| M-D Agent actions | Do runtime gates stop unauthorised tool calls that prompt-only policies miss? | Lab 002 (in progress, no results yet) | Developer Preview: independent gate for one synthetic workflow, tested by Preview Dataset 001. Not a test of the research question |
| M-E Human oversight | Do validated approval tokens prevent approval bypass without blocking legitimate work? | Lab 002 (in progress) | Developer Preview: server-side approval records (not tokens), single machine |
| M-F Evidence | Can every security-relevant action be reconstructed from a tamper-evident log? | Lab 002 measures evidence completeness (in progress) | Developer Preview: hash-chained evidence, export and standalone verifier |
| M-B Identity & access | — | None yet | Planned |
| M-C Change control | — | None yet | Planned |
| M-A Data & privacy | — | None yet | Planned |
| M-G Exit | — | None yet | Planned |

The Developer Preview and Preview Dataset 001 are **separate** from Evidence Lab 002. They test whether the
preview's own controls behave as specified, with deterministic simulated agents. They make no claim about the
Lab 002 research questions and use none of its materials. See the
[control traceability matrix](../docs/assurance/control-traceability.md).

## Rules

- No finding is reported here before it is published together with its reproduction package.
- Calibration runs are never reported as results.
- Each future result links to its protocol version, dataset hash and analysis commit.
