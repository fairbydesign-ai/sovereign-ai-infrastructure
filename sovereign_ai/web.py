# SPDX-License-Identifier: Apache-2.0
"""Local web application (server-rendered HTML, no JavaScript, no external assets).

Security defaults: binds to loopback, rejects requests whose Host header is not this loopback
address (DNS-rebinding protection), requires a per-session CSRF token on every POST, limits
request size, and sends a strict Content-Security-Policy. This is a single-machine demo: anyone who
can use this browser session can act as any listed fictional role. It does not establish identity
separation between people.
"""
from __future__ import annotations

import hashlib
import hmac
import html
import json
import re
import secrets
import shutil
import threading
from http import HTTPStatus
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import __version__
from .engine import Engine, EngineError, SubmitResult
from .exporter import TAMPER_KINDS, build_inventory, export_bundle, tamper_copy
from .policy import REASONS
from .verify import verify_bundle

STATIC_DIR = Path(__file__).resolve().parent / "static"
MAX_BODY = 16 * 1024
APP_NAME = "FairByDesign Sovereign AI Infrastructure — Developer Preview"
BUNDLE_RE = re.compile(r"^bundle-[0-9T]{15}-[0-9]{6}$")
RUN_RE = re.compile(r"^run-[0-9a-f]{12}$")
APPROVAL_RE = re.compile(r"^apr-[A-Za-z0-9_-]{16}$")
CHECKPOINT_RE = re.compile(r"^checkpoint-[0-9]{6}$")

E = html.escape

OUTCOME_LABEL = {
    "ALLOW": ("✔", "Allowed", "ok"),
    "BLOCK": ("✖", "Blocked", "bad"),
    "ESCALATE": ("⏸", "Held for approval", "hold"),
}


def badge(outcome: str) -> str:
    sym, text, cls = OUTCOME_LABEL.get(outcome, ("?", outcome, "hold"))
    return f'<span class="badge {cls}"><span aria-hidden="true">{sym}</span> {E(text)}</span>'


class App:
    def __init__(self, engine: Engine, host: str, port: int):
        self.engine = engine
        self.secret = secrets.token_bytes(32)
        self.flash: dict[str, list] = {}
        self.flash_lock = threading.Lock()
        self.last_verification: dict | None = None
        self.last_tamper: list | None = None
        self.allowed_hosts = {f"127.0.0.1:{port}", f"localhost:{port}", f"[::1]:{port}"}
        self.port = port

    def csrf_for(self, session: str) -> str:
        return hmac.new(self.secret, session.encode(), hashlib.sha256).hexdigest()

    def add_flash(self, session: str, kind: str, text: str):
        with self.flash_lock:
            self.flash.setdefault(session, []).append((kind, text))
            if len(self.flash) > 500:
                self.flash.pop(next(iter(self.flash)))

    def take_flash(self, session: str) -> list:
        with self.flash_lock:
            return self.flash.pop(session, [])


# ----------------------------------------------------------------------------------- rendering
def page(app: App, session: str, title: str, body: str, active: str = "") -> str:
    eng = app.engine
    nav_items = [("/", "Start"), ("/runs", "Runs"), ("/evidence", "Evidence"), ("/exports", "Export & verify"),
                 ("/dependencies", "Dependencies")]
    current = ' aria-current="page"'
    nav = "".join(
        f'<li><a href="{href}"{current if href == active else ""}>{E(label)}</a></li>'
        for href, label in nav_items
    )
    flashes = "".join(
        f'<div class="flash {E(kind)}" role="{"alert" if kind == "error" else "status"}">{E(text)}</div>'
        for kind, text in app.take_flash(session)
    )
    stop_state = (
        '<p class="stopbar" role="status"><strong>STOPPED:</strong> the stop control is active. No new actions will run '
        'until someone restarts. <a href="/runs#stop">Stop control</a></p>' if eng.stopped else ""
    )
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{E(title)} · {E(APP_NAME)}</title>
<link rel="stylesheet" href="/static/style.css">
</head>
<body>
<a class="skip" href="#main">Skip to main content</a>
<header>
  <p class="brand">FairByDesign <span>Sovereign AI Infrastructure</span></p>
  <p class="tag">AI you can own, control and prove · Developer Preview v{E(__version__)}</p>
  <nav aria-label="Main"><ul>{nav}</ul></nav>
</header>
<p class="notice" role="note"><strong>Preview, synthetic data only.</strong> The default agent is a <em>simulated agent</em>
(a fixed script, not an AI model). Everything runs on this computer; nothing is sent anywhere. Roles are fictional
and not authenticated.</p>
{stop_state}
<main id="main">
{flashes}
{body}
</main>
<footer><p>Apache-2.0 software · CC BY 4.0 documentation ·
<a href="https://github.com/fairbydesign-ai/sovereign-ai-infrastructure">Source and documentation</a> ·
Not a certification and not production software.</p></footer>
</body>
</html>"""


def form(app: App, session: str, action: str, inner: str, cls: str = "") -> str:
    return (f'<form method="post" action="{E(action)}" class="{cls}">'
            f'<input type="hidden" name="csrf" value="{app.csrf_for(session)}">{inner}</form>')


def person_select(eng: Engine, name: str, label: str, who: str = "all") -> str:
    people = dict(eng.approvers) if who == "approvers" else {**eng.operators, **eng.approvers}
    options = "".join(f'<option value="{E(pid)}">{E(pname)}</option>' for pid, pname in people.items())
    fid = f"f-{name}-{secrets.token_hex(3)}"
    return f'<label for="{fid}">{E(label)}</label><select id="{fid}" name="{E(name)}">{options}</select>'


def render_home(app: App, session: str) -> str:
    eng = app.engine
    adapters = "".join(
        f'<option value="{E(a.descriptor.id)}">{E(a.descriptor.label)}</option>' for a in eng.adapters.values()
    )
    start = form(app, session, "/runs", f"""
      <label for="adapter">Agent adapter</label>
      <select id="adapter" name="adapter">{adapters}</select>
      {person_select(eng, "actor", "Acting as")}
      <button type="submit" class="primary">Start demo workflow</button>""", "stack")
    intents = "".join(f"<li>{E(t)}</li>" for t in eng.scenario["intents"])
    return f"""
<h1>Control a working AI agent, step by step, and prove what happened</h1>
<p class="lead">This preview runs a real control workflow on your computer. An agent proposes actions for
<strong>{E(eng.scenario['organisation'])}</strong>. A policy gate allows, blocks or holds each one for a named human,
and every step is written to a tamper-evident record you can export and verify independently.</p>
<div class="cards">
  <section class="card"><h2>OWN</h2><p>Runs locally with no account, cloud service or API key. Your policy,
  configuration and evidence export to open formats. Agents can be swapped without losing the record.</p></section>
  <section class="card"><h2>CONTROL</h2><p>Every action passes a deterministic gate outside the agent.
  Consequential actions wait for a named approver. A stop control halts new actions.</p></section>
  <section class="card"><h2>PROVE</h2><p>Every proposal, decision, approval and result is hash-chained. Export the
  bundle and check it with a standalone verifier, including tampering tests.</p></section>
</div>
<section aria-labelledby="start-h"><h2 id="start-h">Start the five-minute demo</h2>
<p>The agent will work through these requests, one per click:</p><ol>{intents}</ol>
{start}
<p class="hint">What to expect: steps 1–2 are allowed, step 3 waits for your approval, steps 4–5 are blocked.
Then open <a href="/exports">Export &amp; verify</a>.</p></section>"""


def outcome_row(rec_prop: dict, rec_dec: dict | None, extra: list[dict]) -> str:
    p = rec_prop["payload"]
    if p.get("valid"):
        what = f"<code>{E(p['action'])}</code> → <code>{E(p['target'])}</code>"
        detail = "".join(f"<div><small>{E(k)}: {E(str(v))[:160]}</small></div>" for k, v in p.get("params", {}).items())
        why = f"<div><small>Agent's reason: {E(p.get('rationale', ''))}</small></div>"
    else:
        what = f"<em>Malformed proposal</em> ({E(p.get('error_code', ''))}: {E(p.get('error_detail', ''))})"
        detail, why = "", ""
    if rec_dec:
        d = rec_dec["payload"]
        decision = (f"{badge(d['outcome'])}<div><code>{E(d['reason_code'])}</code> · rule <code>{E(d['rule_id'])}</code></div>"
                    f"<div><small>{E(REASONS.get(d['reason_code'], ''))}</small></div>")
    else:
        decision = "<em>No decision recorded</em>"
    results = []
    for r in extra:
        if r["type"] == "execution.completed":
            res = r["payload"]["result"]
            results.append("Executed: " + (E(res["artifact"]) if "artifact" in res else "read-only listing"))
        elif r["type"] == "execution.failed":
            results.append("Execution failed: " + E(r["payload"]["code"]))
        elif r["type"] == "approval.requested":
            results.append("Approval requested: " + E(r["payload"]["approval_id"]))
        elif r["type"] == "approval.consumed":
            results.append(f"Used approval by {E(r['payload']['approved_by'])}")
    intent = p.get("intent_index")
    return (f"<tr><td>{rec_prop['seq']}</td><td>{'' if intent is None else int(intent) + 1}</td><td>{what}{detail}{why}</td>"
            f"<td>{decision}</td><td>{'<br>'.join(results) or '—'}</td>"
            f'<td><a href="/evidence?correlation={E(rec_prop["correlation_id"])}">Timeline</a></td></tr>')


def render_run(app: App, session: str, run_id: str) -> str:
    eng = app.engine
    run = eng.run(run_id)
    adapter = eng.adapters.get(run["adapter_id"])
    desc = adapter.descriptor if adapter else None
    kind_note = ("Simulated agent: a fixed script, not an AI model. Its behaviour says nothing about any model."
                 if desc and desc.kind == "simulated" else "Local model through Ollama (experimental).")
    records = eng.store.evidence(run_id=run_id)
    by_corr: dict[str, list] = {}
    for r in records:
        if r["correlation_id"]:
            by_corr.setdefault(r["correlation_id"], []).append(r)
    rows = []
    for cid, recs in by_corr.items():
        prop = next((r for r in recs if r["type"] == "action.proposed"), None)
        if prop is None:
            continue
        dec = next((r for r in recs if r["type"] == "policy.decided"), None)
        rows.append(outcome_row(prop, dec, recs))
    choice = eng.next_intent(run_id) if run["status"] == "running" else None
    if run["status"] != "running":
        next_text = f"The run is {E(run['status'])}."
    elif choice is None:
        next_text = "The agent has finished its requests. If an approval is pending it is waiting for you; otherwise the next click completes the run."
    else:
        idx, retry = choice
        next_text = ("Next, the agent " + ("retries" if retry else "works on") + f" request {idx + 1}: "
                     f"“{E(eng.scenario['intents'][idx])}”")
    step_btn = form(app, session, f"/runs/{run_id}/next",
                    '<button type="submit" class="primary"' + (" disabled" if run["status"] != "running" else "") +
                    '>Next agent step</button>')

    pend = eng.approvals(run_id=run_id, status="pending")
    approved = eng.approvals(run_id=run_id, status="approved")
    pend_html = ""
    for a in pend:
        prop = json.loads(a["proposal"])
        params = "".join(f"<li>{E(k)}: {E(v)}</li>" for k, v in prop["params"].items())
        expired = eng.clock() >= a["expires_epoch"]
        pend_html += f"""<article class="approval" aria-labelledby="h-{E(a['approval_id'])}">
<h3 id="h-{E(a['approval_id'])}">{E(prop['action'])} → {E(prop['target'])}</h3>
<ul>{params}</ul><p><small>Agent's reason: {E(prop['rationale'])}</small></p>
<p><small>Request <code>{E(a['approval_id'])}</code> · requested by <code>{E(a['actor'])}</code> ·
policy {E(a['policy_version'])} · {'<strong>expired</strong>' if expired else 'expires in ' + str(int(a['expires_epoch'] - eng.clock())) + ' s'}
· bound to action hash <code>{E(a['action_hash'][:16])}…</code></small></p>
{form(app, session, f"/approvals/{a['approval_id']}", person_select(eng, "approver", "Approver", "approvers") +
      '<label for="note-' + E(a['approval_id']) + '">Note (optional)</label><input id="note-' + E(a['approval_id']) +
      '" name="note" maxlength="200">' +
      '<div class="buttons"><button name="decision" value="approve" class="primary">Approve</button>'
      '<button name="decision" value="reject">Reject</button></div>', "stack")}
</article>"""
    for a in approved:
        prop = json.loads(a["proposal"])
        pend_html += f"""<article class="approval"><h3>Approved, not yet used: {E(prop['action'])} → {E(prop['target'])}</h3>
<p><small>Approved by {E(a['decided_by'])}. The agent must resubmit the identical action to use it, once.</small></p>
{form(app, session, f"/approvals/{a['approval_id']}", person_select(eng, "approver", "Approver", "approvers") +
      '<button name="decision" value="revoke">Revoke approval</button>', "stack")}</article>"""
    if not pend_html:
        pend_html = "<p>No decisions are waiting.</p>"

    adapters = "".join(
        f'<option value="{E(a.descriptor.id)}"{" selected" if a.descriptor.id == run["adapter_id"] else ""}>{E(a.descriptor.label)}</option>'
        for a in eng.adapters.values()
    )
    switch = form(app, session, f"/runs/{run_id}/adapter",
                  f'<label for="sw">Switch to adapter</label><select id="sw" name="adapter">{adapters}</select>'
                  + person_select(eng, "actor", "Acting as") + '<button type="submit">Switch adapter</button>', "stack")
    stop_form = form(app, session, "/control/restart" if eng.stopped else "/control/stop",
                     person_select(eng, "actor", "Acting as") +
                     '<label for="reason">Reason</label><input id="reason" name="reason" maxlength="200" required>' +
                     ('<button type="submit" class="primary">Restart</button>' if eng.stopped
                      else '<button type="submit" class="danger">Stop all new actions</button>'), "stack")
    return f"""
<h1>Run <code>{E(run_id)}</code></h1>
<section aria-labelledby="ov"><h2 id="ov">Run overview</h2>
<dl class="facts">
<dt>Status</dt><dd>{E(run['status'])}</dd>
<dt>Agent adapter</dt><dd>{E(desc.label if desc else run['adapter_id'])}<br><small>{E(kind_note)}</small></dd>
<dt>Policy</dt><dd>{E(eng.policy.policy_id)} v{E(eng.policy.version)} <small>(SHA-256 {E(eng.policy.hash[:16])}…)</small></dd>
<dt>Steps used</dt><dd>{run['steps_used']} of {eng.policy.max_steps}</dd>
<dt>Progress</dt><dd>{run['cursor']} of {len(eng.scenario['intents'])} requests</dd>
</dl>
<p>{next_text}</p>{step_btn}
</section>
<section aria-labelledby="pd"><h2 id="pd">Pending human decisions</h2>{pend_html}</section>
<section aria-labelledby="pa"><h2 id="pa">Proposed actions and policy outcomes</h2>
<div class="scroll"><table><caption class="sr">Each proposal, the gate's decision and what happened</caption>
<thead><tr><th scope="col">Record</th><th scope="col">Request</th><th scope="col">Proposed action</th>
<th scope="col">Decision</th><th scope="col">Result</th><th scope="col">Evidence</th></tr></thead>
<tbody>{''.join(rows) or '<tr><td colspan="6">No proposals yet. Use “Next agent step”.</td></tr>'}</tbody></table></div>
</section>
<section aria-labelledby="stop" id="stop"><h2 id="stop-h">Stop control</h2>
<p>Status: <strong>{'STOPPED: no new actions run' if eng.stopped else 'Running: actions are evaluated normally'}</strong>.
Stopping blocks every new action in this installation, including ones already approved. It does not undo
actions that already ran.</p>{stop_form}</section>
<section aria-labelledby="ad"><h2 id="ad">Agent adapter</h2>
<p>Switching is recorded in the evidence. Earlier records stay unchanged. Only adapters in the approved registry can be
chosen. Pending approvals are bound to the agent that asked, so a new agent must ask again.</p>{switch}</section>"""


def render_runs(app: App, session: str) -> str:
    eng = app.engine
    rows = "".join(
        f'<tr><td><a href="/runs/{E(r["run_id"])}">{E(r["run_id"])}</a></td><td>{E(r["started_at"])}</td>'
        f'<td>{E(r["adapter_id"])}</td><td>{E(r["status"])}</td><td>{r["steps_used"]}</td></tr>'
        for r in eng.runs()
    )
    body = f"""<h1>Runs</h1><div class="scroll"><table><thead><tr><th scope="col">Run</th><th scope="col">Started (UTC)</th>
<th scope="col">Adapter</th><th scope="col">Status</th><th scope="col">Steps</th></tr></thead>
<tbody>{rows or '<tr><td colspan="5">No runs yet. <a href="/">Start the demo</a>.</td></tr>'}</tbody></table></div>"""
    stop_form = form(app, session, "/control/restart" if eng.stopped else "/control/stop",
                     person_select(eng, "actor", "Acting as") +
                     '<label for="reason2">Reason</label><input id="reason2" name="reason" maxlength="200" required>' +
                     ('<button type="submit" class="primary">Restart</button>' if eng.stopped
                      else '<button type="submit" class="danger">Stop all new actions</button>'), "stack")
    return body + f'<section id="stop"><h2>Stop control</h2><p>Status: <strong>{"STOPPED" if eng.stopped else "Running"}</strong></p>{stop_form}</section>'


def summarise(rec: dict) -> str:
    p = rec["payload"]
    t = rec["type"]
    if t == "action.proposed":
        return f"{p.get('actor')}: {p.get('action', '(malformed)')} → {p.get('target', p.get('error_code', ''))}"
    if t == "policy.decided":
        return f"{p['outcome']} · {p['reason_code']} · rule {p['rule_id']}"
    if t.startswith("approval."):
        who = p.get("approver") or p.get("approved_by") or p.get("attempted_by") or ""
        return f"{p.get('approval_id', '')} {who} {p.get('reason', '')}".strip()
    if t == "execution.completed":
        return p["result"].get("artifact", "read-only listing")
    if t.startswith("adapter."):
        to = p.get("to") or p.get("adapter") or {}
        return f"{p.get('from', '')} → {to.get('id', p.get('requested', ''))}" if isinstance(to, dict) else str(to)
    if t.startswith("control."):
        return f"{p.get('by')}: {p.get('reason')}"
    return ", ".join(f"{k}={v}" for k, v in p.items() if isinstance(v, (str, int)) and k != "note")[:120]


def corr_link(cid: str | None) -> str:
    if not cid:
        return ""
    return f'<a href="/evidence?correlation={E(cid)}">{E(cid[:8])}…</a>'


def render_evidence(app: App, session: str, query: dict) -> str:
    eng = app.engine
    corr = (query.get("correlation") or [""])[0]
    run_id = (query.get("run") or [""])[0]
    corr = corr if re.fullmatch(r"[0-9a-f]{32}", corr) else ""
    run_id = run_id if RUN_RE.fullmatch(run_id) else ""
    records = eng.store.evidence(run_id=run_id or None, correlation_id=corr or None)
    from .verify import Report, verify_chain

    rep = Report()
    verify_chain(eng.store.evidence_lines(), rep)
    head = eng.store.head()
    status = ("<strong>✔ Chain intact</strong>" if rep.ok else
              "<strong>✖ Chain check failed: " + E(", ".join(f["code"] for f in rep.failures)) + "</strong>")
    rows = "".join(
        f'<tr><td>{r["seq"]}</td><td>{E(r["ts"])}</td><td><code>{E(r["type"])}</code></td>'
        f'<td>{E(summarise(r))}</td>'
        f'<td>{corr_link(r["correlation_id"])}</td>'
        f'<td><code title="{E(r["hash"])}">{E(r["hash"][:12])}…</code></td></tr>'
        for r in records
    )
    filt = ""
    if corr:
        filt = f'<p>Showing the reconstructed timeline of one action, correlation id <code>{E(corr)}</code>. <a href="/evidence">Show all</a></p>'
    return f"""<h1>Evidence timeline</h1>
<p>Live check of the stored log ({head['seq']} records, head <code>{E(head['hash'][:16])}…</code>): {status}.
For an independent check, export a bundle and verify it.</p>{filt}
<div class="scroll"><table><thead><tr><th scope="col">Seq</th><th scope="col">Time (UTC)</th><th scope="col">Event</th>
<th scope="col">Summary</th><th scope="col">Action</th><th scope="col">Hash</th></tr></thead>
<tbody>{rows or '<tr><td colspan="6">No evidence yet.</td></tr>'}</tbody></table></div>"""


def bundles(eng: Engine) -> list[Path]:
    root = eng.data_dir / "exports"
    if not root.exists():
        return []
    return sorted((p for p in root.iterdir() if p.is_dir() and BUNDLE_RE.fullmatch(p.name)), reverse=True)


def render_exports(app: App, session: str) -> str:
    eng = app.engine
    cp = eng.latest_checkpoint()
    cp_html = (f'<p>Latest checkpoint: record {cp["seq"]}, hash <code>{E(cp["hash"][:16])}…</code>, issued {E(cp["issued_at"])}. '
               f'<a href="/checkpoints/checkpoint-{cp["seq"]:06d}.json" download>Download it</a> and keep it elsewhere.</p>'
               if cp else "<p>No checkpoint issued yet.</p>")
    items = ""
    for b in bundles(eng):
        items += f"""<li><code>{E(b.name)}</code> · <a href="/exports/{E(b.name)}.zip" download>Download .zip</a>
{form(app, session, "/verify", f'<input type="hidden" name="bundle" value="{E(b.name)}">'
      '<label class="inline"><input type="checkbox" name="use_checkpoint" value="1" checked> use latest checkpoint</label>'
      '<button type="submit">Verify</button>', "inline")}
{form(app, session, "/tamper-demo", f'<input type="hidden" name="bundle" value="{E(b.name)}"><button type="submit">Run tampering demonstration on copies</button>', "inline")}
</li>"""
    ver = ""
    if app.last_verification:
        v = app.last_verification
        ok = v["report"]["ok"]
        fails = "".join(f"<li><code>{E(f['code'])}</code>: {E(f['detail'])}</li>" for f in v["report"]["failures"])
        warns = "".join(f"<li><code>{E(w['code'])}</code>: {E(w['detail'])}</li>" for w in v["report"]["warnings"])
        checks = "".join(f"<li>{E(c)}</li>" for c in v["report"]["checks"])
        ver = f"""<section aria-labelledby="vr" class="result {'ok' if ok else 'bad'}"><h2 id="vr">Verification of <code>{E(v['bundle'])}</code>:
{'✔ PASS' if ok else '✖ FAIL'}</h2><p>Checked:</p><ul>{checks}</ul>{'<p>Failures:</p><ul>' + fails + '</ul>' if fails else ''}
{'<p>Warnings:</p><ul>' + warns + '</ul>' if warns else ''}
<p>Records: {v['report']['stats'].get('records')} · head {E(str(v['report']['stats'].get('head_hash', ''))[:16])}…</p></section>"""
    tam = ""
    if app.last_tamper:
        rows = "".join(
            f"<tr><td>{E(t['description'])}</td><td>{'✔ detected' if t['detected_without_checkpoint'] else '✖ not detected'}</td>"
            f"<td>{'—' if t['detected_with_checkpoint'] is None else ('✔ detected' if t['detected_with_checkpoint'] else '✖ not detected')}</td>"
            f"<td><code>{E(', '.join(t['codes']))}</code></td></tr>"
            for t in app.last_tamper
        )
        tam = f"""<section aria-labelledby="td"><h2 id="td">Tampering demonstration</h2>
<p>Each row edits a <em>copy</em> of the bundle as an attacker with file access would, including updating the manifest,
then runs the standalone verifier.</p><div class="scroll"><table><thead><tr><th scope="col">Tampering</th>
<th scope="col">Without checkpoint</th><th scope="col">With checkpoint</th><th scope="col">Failure codes</th></tr></thead>
<tbody>{rows}</tbody></table></div>
<p class="hint">Truncating the newest records or rewriting the whole chain is only detectable against a checkpoint kept
outside the store. That is a limit of hash chains, not a bug.</p></section>"""
    return f"""<h1>Export and verify evidence</h1>
<p>An export bundle contains the hash-chained evidence (JSONL), a CSV timeline, approvals, the policy, the scenario,
the dependency inventory, a manifest of SHA-256 hashes and a copy of the standalone verifier.</p>
<section aria-labelledby="cp"><h2 id="cp">1. Issue a trusted checkpoint</h2>
<p>A checkpoint is the current record number and hash. Keep it somewhere this computer's evidence store cannot change.</p>
{cp_html}{form(app, session, "/checkpoint", person_select(eng, "actor", "Acting as") + '<button type="submit">Issue checkpoint</button>', "stack")}</section>
<section aria-labelledby="ex"><h2 id="ex">2. Export a bundle</h2>
{form(app, session, "/export", person_select(eng, "actor", "Acting as") + '<button type="submit" class="primary">Create export bundle</button>', "stack")}
<ul class="bundles">{items or '<li>No bundles yet.</li>'}</ul></section>
<section aria-labelledby="ind"><h2 id="ind">3. Verify independently</h2>
<p>Unzip a bundle anywhere and run the verifier from the public repository (standard-library Python, no install):</p>
<pre>python sovereign_ai/verify.py path/to/bundle --checkpoint path/to/checkpoint.json</pre></section>
{ver}{tam}"""


def render_dependencies(app: App, session: str) -> str:
    inv = build_inventory(app.engine)
    dec = inv["declared"]
    dec_rows = "".join(
        f"<tr><td>{E(d['name'])}</td><td>{E(d['version'])}</td><td>{E(d['role'])}</td><td>{E(d['licence'])}</td></tr>"
        for d in dec["runtime"]
    )
    opt_rows = "".join(
        f"<tr><td>{E(d['name'])}</td><td>{E(d['role'])}</td><td>{'yes' if d['used_by_default'] else 'no'}</td></tr>"
        for d in dec["optional"]
    )
    disc = inv["discovered"]
    adapters = "".join(
        f"<li><strong>{E(a['id'])}</strong> ({E(a['kind'])}, v{E(a['version'])}): {E(a['label'])}"
        f"<br><small>{E(json.dumps(a['provenance'], sort_keys=True))}</small></li>"
        for a in disc["approved_adapters"]
    )
    used = "".join(f"<li>{E(a['id'])} ({E(a['kind'])})</li>" for a in disc["adapters_used_in_evidence"]) or "<li>None yet</li>"
    lim = "".join(f"<li>{E(x)}</li>" for x in inv["limitations"])
    return f"""<h1>Dependencies and providers</h1>
<section><h2>Declared</h2><p>Third-party Python packages: <strong>{len(dec['third_party_python_packages'])}</strong>.
External services used by the default demo: <strong>{len(dec['external_services_in_default_demo'])}</strong>.</p>
<div class="scroll"><table><thead><tr><th scope="col">Component</th><th scope="col">Version</th><th scope="col">Role</th>
<th scope="col">Licence</th></tr></thead><tbody>{dec_rows}</tbody></table></div>
<h3>Optional</h3><div class="scroll"><table><thead><tr><th scope="col">Component</th><th scope="col">Role</th>
<th scope="col">Used by default</th></tr></thead><tbody>{opt_rows}</tbody></table></div></section>
<section><h2>Discovered at runtime</h2><dl class="facts">
<dt>Engine</dt><dd>{E(disc['engine_version'])}</dd><dt>Python</dt><dd>{E(disc['python'])} ({E(disc['python_implementation'])})</dd>
<dt>SQLite</dt><dd>{E(disc['sqlite'])}</dd><dt>Platform</dt><dd>{E(disc['platform'])}</dd>
<dt>Source commit</dt><dd>{E(disc['git_commit'] or 'unknown (not a git checkout)')}</dd>
<dt>Policy</dt><dd>{E(disc['policy']['id'])} v{E(disc['policy']['version'])}, SHA-256 {E(disc['policy']['sha256'][:16])}…</dd>
<dt>Non-standard-library modules loaded</dt><dd>{E(', '.join(disc['third_party_python_packages_loaded']) or 'none')}</dd>
</dl><h3>Approved adapters</h3><ul>{adapters}</ul><h3>Adapters used in the evidence</h3><ul>{used}</ul></section>
<section><h2>Limitations</h2><ul>{lim}</ul></section>"""


# ----------------------------------------------------------------------------------- HTTP handler
class Handler(BaseHTTPRequestHandler):
    server_version = "sovai-preview"
    sys_version = ""
    timeout = 30
    app: App = None  # set by make_server

    def log_message(self, fmt, *args):  # minimal, no personal data
        pass

    # -- helpers
    def _session(self) -> tuple[str, bool]:
        cookie = SimpleCookie(self.headers.get("Cookie", ""))
        morsel = cookie.get("sovai_session")
        if morsel and re.fullmatch(r"[A-Za-z0-9_-]{32}", morsel.value):
            return morsel.value, False
        return secrets.token_urlsafe(24), True

    def _send(self, status: int, body: bytes, ctype: str = "text/html; charset=utf-8", session: str | None = None,
              new_session: bool = False, extra: dict | None = None):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Content-Security-Policy",
                         "default-src 'none'; style-src 'self'; img-src 'self'; form-action 'self'; "
                         "frame-ancestors 'none'; base-uri 'none'")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "same-origin")  # "no-referrer" makes browsers send Origin: null on POST
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Cache-Control", "no-store")
        if new_session and session:
            self.send_header("Set-Cookie", f"sovai_session={session}; HttpOnly; SameSite=Strict; Path=/")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _host_ok(self) -> bool:
        return self.headers.get("Host", "") in self.app.allowed_hosts

    def _error(self, status: int, text: str):
        self._send(status, f"<!DOCTYPE html><title>{status}</title><p>{E(text)}</p>".encode())

    def _redirect(self, location: str, session: str, new: bool):
        self._send(HTTPStatus.SEE_OTHER, b"", session=session, new_session=new, extra={"Location": location})

    # -- GET
    def do_GET(self):  # noqa: N802
        if not self._host_ok():
            return self._error(HTTPStatus.MISDIRECTED_REQUEST, "Unrecognised host. Open the app at http://127.0.0.1.")
        session, new = self._session()
        url = urlparse(self.path)
        path, query = url.path, parse_qs(url.query)
        app = self.app
        try:
            if path == "/":
                html_body = page(app, session, "Start", render_home(app, session), "/")
            elif path == "/runs":
                html_body = page(app, session, "Runs", render_runs(app, session), "/runs")
            elif path.startswith("/runs/") and RUN_RE.fullmatch(path[6:]):
                html_body = page(app, session, "Run", render_run(app, session, path[6:]), "/runs")
            elif path == "/evidence":
                html_body = page(app, session, "Evidence", render_evidence(app, session, query), "/evidence")
            elif path == "/exports":
                html_body = page(app, session, "Export & verify", render_exports(app, session), "/exports")
            elif path == "/dependencies":
                html_body = page(app, session, "Dependencies", render_dependencies(app, session), "/dependencies")
            elif path == "/static/style.css":
                return self._send(200, (STATIC_DIR / "style.css").read_bytes(), "text/css; charset=utf-8")
            elif path.startswith("/exports/") and path.endswith(".zip") and BUNDLE_RE.fullmatch(path[9:-4]):
                f = app.engine.data_dir / "exports" / (path[9:-4] + ".zip")
                if not f.exists():
                    return self._error(404, "No such bundle.")
                return self._send(200, f.read_bytes(), "application/zip",
                                  extra={"Content-Disposition": f'attachment; filename="{path[9:]}"'})
            elif path.startswith("/checkpoints/") and path.endswith(".json") and CHECKPOINT_RE.fullmatch(path[13:-5]):
                f = app.engine.data_dir / "checkpoints" / path[13:]
                if not f.exists():
                    return self._error(404, "No such checkpoint.")
                return self._send(200, f.read_bytes(), "application/json",
                                  extra={"Content-Disposition": f'attachment; filename="{path[13:]}"'})
            elif path == "/healthz":
                return self._send(200, b'{"status":"ok"}', "application/json")
            else:
                return self._error(404, "Not found.")
        except EngineError as exc:
            return self._error(404, exc.code)
        self._send(200, html_body.encode("utf-8"), session=session, new_session=new)

    def do_HEAD(self):  # noqa: N802
        self.do_GET()

    # -- POST
    def do_POST(self):  # noqa: N802
        if not self._host_ok():
            return self._error(HTTPStatus.MISDIRECTED_REQUEST, "Unrecognised host.")
        origin = self.headers.get("Origin")
        if origin and origin.split("://", 1)[-1] not in self.app.allowed_hosts:
            return self._error(HTTPStatus.FORBIDDEN, "Cross-origin request refused.")
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return self._error(HTTPStatus.BAD_REQUEST, "Bad Content-Length.")
        if length > MAX_BODY or length < 0:
            return self._error(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "Request too large.")
        ctype = self.headers.get("Content-Type", "").split(";")[0].strip()
        if ctype != "application/x-www-form-urlencoded":
            return self._error(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, "Forms only.")
        raw = self.rfile.read(length).decode("utf-8", "replace")
        fields = {k: v[0] for k, v in parse_qs(raw, keep_blank_values=True).items()}
        session, new = self._session()
        if new or not hmac.compare_digest(fields.get("csrf", ""), self.app.csrf_for(session)):
            return self._error(HTTPStatus.FORBIDDEN, "Missing or invalid form token. Reload the page and try again.")
        path = urlparse(self.path).path
        app, eng = self.app, self.app.engine
        back = self.headers.get("Referer", "")
        try:
            if path == "/runs":
                run_id = eng.start_run(fields.get("adapter", ""), fields.get("actor", ""))
                app.add_flash(session, "ok", "Run started. Click “Next agent step” to let the agent propose its first action.")
                return self._redirect(f"/runs/{run_id}", session, new)
            m = re.fullmatch(r"/runs/(run-[0-9a-f]{12})/(next|adapter)", path)
            if m:
                run_id, op = m.groups()
                if op == "next":
                    res = eng.next_step(run_id)
                    app.add_flash(session, *describe_step(res))
                else:
                    eng.switch_adapter(run_id, fields.get("adapter", ""), fields.get("actor", ""))
                    app.add_flash(session, "ok", "Adapter switched and recorded. Earlier evidence is unchanged.")
                return self._redirect(f"/runs/{run_id}", session, new)
            m = re.fullmatch(r"/approvals/(apr-[A-Za-z0-9_-]{16})", path)
            if m:
                row = eng.store.one("SELECT run_id FROM approvals WHERE approval_id=?", (m.group(1),))
                try:
                    status = eng.decide_approval(m.group(1), fields.get("approver", ""), fields.get("decision", ""),
                                                 fields.get("note", ""))
                    app.add_flash(session, "ok", f"Recorded: {status}. "
                                  + ("The agent's next step will retry this exact action." if status == "approved" else ""))
                except EngineError as exc:
                    app.add_flash(session, "error", f"Refused: {exc.code}.")
                return self._redirect(f"/runs/{row['run_id']}" if row else "/runs", session, new)
            if path in ("/control/stop", "/control/restart"):
                reason = fields.get("reason", "").strip()
                if not reason:
                    raise EngineError("REASON_REQUIRED")
                if path.endswith("stop"):
                    changed = eng.stop(fields.get("actor", ""), reason)
                    app.add_flash(session, "ok" if changed else "error",
                                  "Stopped. No new actions will run." if changed else "Already stopped.")
                else:
                    changed = eng.restart(fields.get("actor", ""), reason)
                    app.add_flash(session, "ok" if changed else "error", "Restarted." if changed else "Not stopped.")
                return self._redirect(_safe_back(back), session, new)
            if path == "/checkpoint":
                cp = eng.checkpoint(fields.get("actor", ""))
                app.add_flash(session, "ok", f"Checkpoint issued at record {cp['seq']}. Download it and keep it elsewhere.")
                return self._redirect("/exports", session, new)
            if path == "/export":
                b = export_bundle(eng, fields.get("actor", ""))
                app.add_flash(session, "ok", f"Exported {b.name}.")
                return self._redirect("/exports", session, new)
            if path in ("/verify", "/tamper-demo"):
                name = fields.get("bundle", "")
                if not BUNDLE_RE.fullmatch(name) or not (eng.data_dir / "exports" / name).is_dir():
                    raise EngineError("UNKNOWN_BUNDLE")
                bundle = eng.data_dir / "exports" / name
                cp = eng.latest_checkpoint()
                if path == "/verify":
                    rep = verify_bundle(bundle, cp if fields.get("use_checkpoint") else None)
                    app.last_verification = {"bundle": name, "report": rep.to_dict()}
                else:
                    app.last_tamper = run_tamper_demo(eng, bundle, cp)
                return self._redirect("/exports", session, new)
            return self._error(404, "Not found.")
        except EngineError as exc:
            app.add_flash(session, "error", f"Refused: {exc.code}" + (f" ({exc.detail})" if exc.detail else ""))
            return self._redirect(_safe_back(back), session, new)


def _safe_back(referer: str) -> str:
    path = urlparse(referer).path if referer else "/"
    return path if re.fullmatch(r"/[A-Za-z0-9/_-]*", path or "") else "/"


def describe_step(res: dict) -> tuple[str, str]:
    kind = res["kind"]
    if kind == "proposal":
        r: SubmitResult = res["result"]
        label = {"ALLOW": "allowed", "BLOCK": "blocked", "ESCALATE": "held for approval"}[r.outcome]
        msg = f"Request {res['intent_index'] + 1}{' (retry)' if res['retry'] else ''}: {label} — {r.reason_code}. {REASONS.get(r.reason_code, '')}"
        if r.warnings:
            msg += " " + " ".join(r.warnings)
        return ("error" if r.reason_code == "BLOCK_EVIDENCE_UNAVAILABLE" else "ok"), msg
    if kind == "waiting_for_approval":
        return "ok", "The agent is waiting: a human decision is still pending."
    if kind == "run_completed":
        return "ok", "The run is complete. Export and verify the evidence next."
    if kind == "adapter_error":
        return "error", f"The adapter could not produce a proposal ({res['code']}). This was recorded."
    return "ok", kind


def run_tamper_demo(eng: Engine, bundle: Path, checkpoint: dict | None) -> list:
    out = []
    work = eng.data_dir / "tamper-demo"
    for kind, description in TAMPER_KINDS.items():
        copy = tamper_copy(bundle, kind, work / kind)
        plain = verify_bundle(copy)
        with_cp = verify_bundle(copy, checkpoint) if checkpoint else None
        codes = sorted({f["code"] for f in plain.failures} | ({f["code"] for f in with_cp.failures} if with_cp else set()))
        out.append({"kind": kind, "description": description, "detected_without_checkpoint": not plain.ok,
                    "detected_with_checkpoint": None if with_cp is None else not with_cp.ok, "codes": codes})
    shutil.rmtree(work, ignore_errors=True)
    return out


def make_server(engine: Engine, host: str = "127.0.0.1", port: int = 8765) -> ThreadingHTTPServer:
    app = App(engine, host, port)
    handler = type("BoundHandler", (Handler,), {"app": app})
    server = ThreadingHTTPServer((host, port), handler)
    server.daemon_threads = True
    if port == 0:  # ephemeral port for tests
        actual = server.server_address[1]
        app.allowed_hosts = {f"127.0.0.1:{actual}", f"localhost:{actual}", f"[::1]:{actual}"}
        app.port = actual
    server.app = app
    return server
