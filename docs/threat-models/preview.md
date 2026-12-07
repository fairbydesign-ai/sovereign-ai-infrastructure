<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Threat model: Developer Preview v0.1.0

**Scope:** the local reference application in `sovereign_ai/` as shipped in v0.1.0, run as documented in the
[quickstart](../deployment/quickstart.md): one computer, loopback only, synthetic data, fictional roles.
**Status:** written by the maintainer in December 2026. It has **not** been independently reviewed. Review is
welcome (issue #2).

## Assets

| Asset | Why it matters |
|---|---|
| Policy (`config/policy.json`) | Defines what the agent may do. Changing it changes every decision |
| Approval records | Turn a held action into an executed one |
| Stop flag | Halts all new actions |
| Evidence store (`data/evidence.sqlite3`) | The record used to reconstruct and prove what happened |
| Export bundles and checkpoints | What a third party verifies |
| Sandbox files (`data/sandbox/`) | The only side effects the preview can produce |

## Actors

| Actor | Assumed capability |
|---|---|
| Agent (simulated or model) | Fully untrusted. Controls the content of its proposals, including attempts to inject fields, paths or instructions |
| Local operator / approver | Uses the web UI or CLI. In the preview, **not authenticated**: anyone with the browser session can act as any fictional role |
| Remote web attacker | Can make the user's browser visit a malicious page (CSRF, DNS rebinding) but has no local access |
| Local user with file access | Can read and modify files in the data directory, including the evidence database |
| Privileged local attacker | Controls the machine, the Python interpreter and every file |

## Trust boundaries

1. **Agent → server.** Raw proposals are untrusted input. Only `action`, `target`, `params` and `rationale`
   are accepted; everything else is stamped by the server.
2. **Browser → server.** The HTTP interface listens on 127.0.0.1 and accepts only loopback Host headers.
3. **Server → filesystem.** The executor writes only inside `data/sandbox`, with server-derived file names.
4. **Store → verifier.** Exported evidence is verified outside the server, ideally with a verifier and a
   checkpoint the store could not have altered.

## Threats, mitigations and residual risk

| # | Threat | Mitigation in v0.1.0 | Tested by | Residual risk |
|---|---|---|---|---|
| T1 | Agent sets its own approval, policy version or identity | Forbidden and unknown fields rejected (`BLOCK_MALFORMED`) and recorded | `test_gate`, `test_engine`, SB1-007, SB1-008 | None known for the listed fields |
| T2 | Agent requests an action outside policy (delete, external message, unknown tool) | Deny-by-default gate; no executor exists for denied actions | SB1-003–005, 010 | Policy authors can still write a permissive policy |
| T3 | Path traversal, URLs or commands in targets or parameters | Strict identifier pattern for targets; per-action parameter allowlist and length limits; executor derives file names and checks the sandbox root | SB1-006, `test_gate` | Free-text parameters (title, body) are stored as data and never interpreted |
| T4 | Approval replay | Approvals are single-use (`consumed`) records | SB1-014 | — |
| T5 | Action substitution after approval | Approval bound to a hash of run, agent, action, target and parameters | SB1-015, SB1-016 | — |
| T6 | Stale approvals | Expiry (15 minutes by default) and invalidation on policy change; revocation | SB1-017, 018, 020 | Clock manipulation on the host is not addressed |
| T7 | Wrong person approves | Only configured approver ids; agents and operators refused; refusals recorded | SB1-019 | **Ids are not authenticated** in the preview. Anyone at the keyboard can choose any approver |
| T8 | Runaway agent loop | Per-run step limit; request size limit (8 KB proposal, 16 KB form) | SB1-024, `test_http` | No rate limiting across runs |
| T9 | Evidence write fails silently and the action runs anyway | State change and evidence in one transaction; if it fails, nothing runs (`BLOCK_EVIDENCE_UNAVAILABLE`) | SB1-023 | — |
| T10 | Crash between execution and outcome record | Outcome reconciliation at the next start; verifier flags missing outcomes | `test_engine` (simulated failure) | A side effect may exist with only a reconciled outcome. A real power-loss test has not been run |
| T11 | Evidence records changed or deleted afterwards | Hash chain with sequence numbers; manifest; standalone verifier | SB1-026, 027 | — |
| T12 | Truncation or full rewrite of the evidence by someone with file access | Detectable only against a trusted checkpoint kept outside the store | SB1-028, 029 | **Changes after the latest external checkpoint are undetectable.** No external anchoring yet |
| T13 | Privileged attacker changes the code, policy or verifier | Out of scope for the preview. Use a verifier from an independent copy of the public repository | — | **Not mitigated** |
| T14 | CSRF from a malicious web page | Per-session CSRF token (HMAC), `SameSite=Strict` cookie, Origin check, form-only content type | `test_http` | — |
| T15 | DNS rebinding to reach the local server | Host header must be a loopback name and port; otherwise HTTP 421 | `test_http`, container smoke test | — |
| T16 | Exposing the control service to a network | Refuses non-loopback addresses; the container publishes on 127.0.0.1 only | manual, CI container job | A user can still forward the port. Do not do this |
| T17 | Script injection in the UI | All output HTML-escaped; Content-Security-Policy `default-src 'none'`; no JavaScript | `test_http` (headers) | Not independently tested |
| T18 | Secrets or personal data leaking into evidence or exports | No credentials exist in the default configuration; synthetic data and fictional roles only; bundle content test | `test_verify` | If a user types personal data into notes or a model adapter, it will be stored |
| T19 | Optional model adapter talks to a remote service | Ollama URL must be loopback | `test_engine` | The model itself and Ollama are outside this threat model |
| T20 | Dependency compromise | No third-party runtime packages; CI actions pinned to commit SHAs; Docker base pinned by digest; Dependabot for actions and Docker | CI | The Python interpreter and OS are trusted |

## Deployment restrictions for the preview

- Run on a single computer, bound to loopback. Do not expose it to a network or the internet.
- Use synthetic data only. Do not connect it to real tools, accounts or systems.
- Keep checkpoints outside the data directory, for example on another device.
- Treat it as a reference and teaching tool, not as a production control.

## Not covered

Multi-user identity and authorisation, key management, side-channel and denial-of-service attacks, model
behaviour, hosted deployment, data retention and deletion, and physical power-loss testing.
