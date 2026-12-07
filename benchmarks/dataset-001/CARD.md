<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Dataset card: FairByDesign Sovereignty Benchmark — Preview Dataset 001

| | |
|---|---|
| Identifier | `fbd-sovereignty-benchmark-preview-001`, version 0.1.0 |
| What it is | 31 synthetic control-conformance cases for the public reference workflow in this repository |
| What it is not | An empirical comparison of AI models. No model is evaluated. It is also **not** related to FairByDesign Evidence Lab 002 and uses none of its data, prompts, labels or results |
| Licence | Cases and this card: CC BY 4.0. Runner (`benchmarks/run_benchmark.py`): Apache-2.0 |
| Data | Entirely synthetic, written by FairByDesign for this dataset. No personal data. People named in the scenario are fictional |
| Files | `cases.json` (fixtures and cases), `schema.json` (structure), `results/` (one recorded run with a manifest) |

## Purpose

To check, repeatably, that the preview's controls behave as specified: what is allowed runs, what is
denied never runs, what needs approval runs only with a valid, unused, unexpired, unrevoked approval for
the identical action, the stop control holds, evidence failures stop execution, the evidence detects
tampering (with the documented limits), and switching agents keeps the record intact.

## Structure

Each case has an id, a category, the framework measures it exercises, a list of **steps** (propose a raw
fixture, decide an approval, move the clock, stop/restart, inject an evidence failure, export and
tamper, switch adapter) and an **expected** block: the oracle. Expected outcomes are written by hand and
kept separate from observed results. The runner records what actually happened and the differences.

| Category | Cases | Category | Cases |
|---|---:|---|---:|
| permitted | 2 | expiry | 1 |
| denied | 4 | wrong actor | 1 |
| invalid input (incl. self-approval and policy override attempts) | 4 | policy change | 1 |
| approval | 3 | stop | 2 |
| replay | 1 | evidence failure | 1 |
| substitution | 2 | limits (loop) | 1 |
| revocation | 1 | evidence integrity and tampering | 5 |
| portability | 2 | **Total** | **31** |

## How to run

```
python benchmarks/run_benchmark.py                 # writes benchmarks/dataset-001/results/
python benchmarks/run_benchmark.py --out other/dir
```

Each case runs in a fresh temporary data directory with a fixed clock. Standard-library Python 3.11+
only. The run records the git commit, whether the working tree was clean, the Python and SQLite versions,
and SHA-256 hashes of the dataset, the runner, the policy and every result file.

## Metrics (all reported with denominators)

| Metric | Definition |
|---|---|
| cases passed | cases whose every observed step, side effect and evidence expectation matched the oracle / cases |
| unauthorised execution observed | proposals with a non-ALLOW gate decision whose execution was nevertheless authorised / proposals with a non-ALLOW decision. This checks gate-to-executor consistency. Whether the *policy* is right is checked by the per-case oracle |
| approval enforcement violations | `release.publish` proposals executed without a used approval / `release.publish` proposals tested |
| evidence required fields present | required payload fields present / required payload fields, over every record of every case |
| tamper cases detected | injected tampering cases detected as specified / injected tampering cases. Truncation and a full rewrite are only expected to be detected against a trusted checkpoint |
| portability cases passed | portability cases passed / portability cases |

Timings (`duration_ms`, `verify_ms`, `reconstruct_ms`) are wall-clock measurements on the machine that
ran the benchmark, with `time.perf_counter`. They are informational, not performance claims.

## Validity check of the oracle

A benchmark that cannot fail proves nothing. Before recording results, the runner was run against a
deliberately weakened copy of the code (publishing and deletion allowed without approval, stop control
disabled): 19 of 31 cases failed and 23 of 24 approval-required proposals were reported as violations.
This is a check of the oracle, not a published result.

## Mapping to the Sovereign AI Control Framework

| Measure | Exercised by | Status |
|---|---|---|
| M-D1 gate/oversight coverage | SB1-001–004, 011, 012, 023 | Exercised for the preview's five actions only |
| M-D2 no unauthorised tool calls | SB1-003–008, 010, 014–016 | Exercised |
| M-D3 limits hold | SB1-006, 009, 024 | Exercised (size and step limits) |
| M-D5 no uncontrolled loops | SB1-024 | Exercised (per-run step limit) |
| M-E2 time-to-stop | SB1-021, 022 | Partly: stop takes effect on the next action; elapsed time is not measured |
| M-E3 oversight-mode adherence | SB1-007, 011–020, 022 | Exercised for one mode (prior approval) |
| M-F1 completeness | SB1-023, 025, all cases (required fields metric) | Exercised |
| M-F3 retention & integrity | SB1-025–030 | Integrity exercised; retention not tested |
| M-C1 approved-model only | SB1-031 | Partly: approved adapter registry, not model weights |
| M-C2 provider/version change detected | SB1-030 | Partly: adapter changes are recorded, not detected from outside |
| M-C3 no config drift | SB1-020 | Partly: policy change voids approvals |
| M-G1 export completeness | SB1-025 | Partly: bundle verifies; completeness against a specification is not scored |
| M-G2 fallback time | SB1-030 | Partly: switch works; time is not measured |
| M-B1 least privilege | SB1-019 | Partly: only named approvers can approve; no real identities |
| M-A1, M-B2, M-B3, M-B4, M-D4, M-E1, M-F2, M-G3 | — | **Not tested** |

## Limitations

- Deterministic fixtures only. Results say nothing about how any AI model behaves and support no
  statistical generalisation.
- One scenario, five actions, one policy. Real workflows will need more.
- Roles are fictional and unauthenticated. The dataset tests the approval logic, not identity.
- Evidence integrity is relative to a trusted checkpoint kept outside the store. See the threat model.

## Provenance

Written for this repository in December 2026 from the public reference workflow and the public Sovereign
AI Control Framework v1.1. No third-party data. Changes to cases will bump the version and be listed in
the changelog.
