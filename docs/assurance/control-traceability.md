<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Control traceability: Developer Preview v0.1.0

From each measure of the [Sovereign AI Control Framework v1.1](../framework/sovereign-ai-control-framework.md)
to the code, the tests, the evidence and an honest status. Measure ids and names are the framework's own.

Status values: **Exercised** (the preview implements and tests it for its scope), **Partial** (some of the
measure is implemented or tested, with the gap stated), **Not tested** (nothing in the preview supports it yet).
"Exercised" never means an organisation meets the measure: the preview covers one synthetic workflow.

| Measure | Code | Tests and benchmark cases | Evidence produced | Status and gap |
|---|---|---|---|---|
| **M-A1** no cross-subject leakage / minimisation drift | — | — | — | **Not tested.** The preview uses synthetic data only |
| **M-B1** least-privilege | `engine._person`, `decide_approval` (only named approvers; agents and operators cannot approve) | `test_engine.Approvals.test_wrong_actor_and_agent_cannot_approve`; SB1-019 | `approval.denied` | **Partial.** Role checks exist; identities are fictional and unauthenticated |
| **M-B2** revocation time | — | — | — | **Not tested** (approval revocation exists, but M-B2 concerns access revocation) |
| **M-B3** no shared accounts | — | — | — | **Not tested.** The local demo is effectively a shared session |
| **M-B4** key/secret rotation | — | — | — | **Not tested.** The preview holds no keys or secrets beyond a per-process CSRF key |
| **M-C1** approved-model only | `adapters.load_registry`, `Engine.switch_adapter` | `test_unapproved_adapter_refused_and_recorded`; SB1-031 | `adapter.change_rejected` | **Partial.** Approved adapter registry; no model-weight verification |
| **M-C2** provider/version change detected | `Engine.switch_adapter`; Ollama `discover()` records the model digest | `test_switch_preserves_evidence_and_is_recorded`; SB1-030 | `adapter.selected`, `adapter.changed` | **Partial.** Changes made through the app are recorded; changes outside it are not detected |
| **M-C3** no config drift | Approvals bound to policy version and hash; every decision records the policy hash | `test_policy_change_invalidates_approval`; SB1-020 | `policy.decided.policy_hash`, `approval.invalidated` | **Partial.** No drift detection against a baseline |
| **M-D1** gate/oversight coverage | `Engine.submit`: every adapter proposal goes through `policy.decide` | `test_engine`, `test_http` full workflow; SB1-001–004, 011, 012, 023 | `action.proposed` + `policy.decided` for every proposal | **Exercised** for the preview's five actions |
| **M-D2** no unauthorised tool calls | Deny-by-default gate; forbidden fields; executor allowlist | `test_gate`; SB1-003–008, 010, 014–016; metric *unauthorised execution observed* 0/36 in the recorded run | `execution.authorized` only after `ALLOW` (checked by the verifier) | **Exercised** |
| **M-D3** limits hold | Proposal size and length limits; HTTP body limit; step limit | `test_gate.test_bounds`, `test_http.test_body_size_and_content_type_limits`; SB1-006, 009, 024 | `policy.decided` with `BLOCK_MALFORMED` / `BLOCK_STEP_LIMIT` | **Exercised** |
| **M-D4** rollback works | — | — | — | **Not tested.** No rollback; drafts and releases stay in the sandbox |
| **M-D5** no uncontrolled loops | Per-run step limit | `test_step_limit`; SB1-024 | `BLOCK_STEP_LIMIT` | **Exercised** (one loop pattern) |
| **M-E1** meaningful intervention rate | — | — | Approvals and rejections are recorded and could feed it | **Not tested.** Needs real operation, not fixtures |
| **M-E2** time-to-stop | `Engine.stop`, gate checks the stop flag first | `StopControl` tests; SB1-021, 022 | `control.stopped`, `control.restarted`, `BLOCK_STOPPED` | **Partial.** Stop takes effect on the next action; elapsed time is not measured |
| **M-E3** oversight-mode adherence | Prior-approval mode for `release.publish`; single use, expiry, revocation, rejection, binding | `Approvals` tests; SB1-007, 011–020, 022; metric *approval enforcement violations* 0/24 | `approval.*`, `ALLOW_APPROVED` | **Exercised** for one mode (prior approval) |
| **M-F1** completeness | Proposal, decision, approval, execution and outcome recorded with correlation ids; no action without evidence | `EvidenceFailure`; SB1-023; metric *required fields present* 1093/1093 | All event types | **Exercised** |
| **M-F2** time-to-reconstruct | `verify.reconstruct`, `python -m sovereign_ai reconstruct` | `test_reconstruct_one_action`; benchmark records `reconstruct_ms` | Timeline per correlation id | **Partial.** Measured on one machine; no target or trend |
| **M-F3** retention & integrity | Hash chain, manifest, standalone verifier, trusted checkpoints | `test_verify`; SB1-025–030; metric *tamper cases detected* 4/4 | Export bundle, checkpoint | **Partial.** Integrity exercised; retention not implemented |
| **M-G1** export completeness | `exporter.export_bundle` (evidence, approvals, policy, scenario, roles, inventory, manifest, verifier) | `test_bundle_contents_and_pass`; SB1-025 | Export bundle | **Partial.** No completeness check against a specification |
| **M-G2** fallback time | Adapter switch keeps the evidence | SB1-030 | `adapter.changed` | **Partial.** Switch works; time not measured |
| **M-G3** exit-test recency | — | — | — | **Not tested** |

**Summary for v0.1.0:** of 22 measures, 6 exercised, 9 partial and 7 not tested, all within the scope of one
synthetic workflow. Numbers are from the recorded run in
[`benchmarks/dataset-001/results/`](../../benchmarks/dataset-001/results/).
