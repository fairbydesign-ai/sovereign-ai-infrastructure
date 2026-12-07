# SPDX-License-Identifier: Apache-2.0
"""The control engine: runs, proposals, the gate, human approvals, stop/restart and evidence.

Every state-changing path goes through ``Engine.submit`` (actions) or the approval/control methods,
and every one of them writes its evidence in the same transaction as the state change.
"""
from __future__ import annotations

import json
import os
import secrets
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from . import __version__
from .adapters import AdapterError, load_registry
from .canonical import canonical_hash, iso_utc
from .executor import ExecutionError, Sandbox
from .policy import ALLOW, BLOCK, ESCALATE, Decision, GateContext, Policy, decide
from .proposal import Proposal, ProposalError, summarise_rejected, validate_agent_output
from .store import EvidenceUnavailable, Store

DEFAULT_CONFIG_DIR = Path(__file__).resolve().parent / "config"


class EngineError(Exception):
    """A request was refused. ``code`` is stable and shown to the user."""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail


@dataclass
class SubmitResult:
    correlation_id: str
    outcome: str
    reason_code: str
    rule_id: str
    detail: str = ""
    recorded: bool = True
    approval_id: str | None = None
    execution: dict | None = None
    warnings: list = field(default_factory=list)


class Engine:
    def __init__(self, data_dir: Path, config_dir: Path | None = None, clock=time.time, env=None):
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.config_dir = Path(config_dir) if config_dir else DEFAULT_CONFIG_DIR
        self.clock = clock
        self.lock = threading.RLock()
        self.policy = Policy.load(self.config_dir / "policy.json")
        self.people = json.loads((self.config_dir / "people.json").read_text(encoding="utf-8"))
        self.scenario = json.loads((self.config_dir / "scenario.json").read_text(encoding="utf-8"))
        self.scenario_hash = canonical_hash(self.scenario)
        self.declared_dependencies = json.loads((self.config_dir / "dependencies.json").read_text(encoding="utf-8"))
        self.operators = {p["id"]: p["name"] for p in self.people["operators"]}
        self.approvers = {p["id"]: p["name"] for p in self.people["approvers"]}
        self.adapters = load_registry(self.config_dir, self.scenario["documents"], env if env is not None else os.environ)
        self.store = Store(self.data_dir / "evidence.sqlite3")
        self.sandbox = Sandbox(self.data_dir / "sandbox", self.scenario["documents"])
        self.reconcile()

    # ------------------------------------------------------------------ helpers
    def now(self) -> tuple[float, str]:
        t = self.clock()
        return t, iso_utc(t)

    def close(self):
        self.store.close()

    @property
    def stopped(self) -> bool:
        return self.store.get_control("stopped", "0") == "1"

    def run(self, run_id: str):
        row = self.store.one("SELECT * FROM runs WHERE run_id=?", (run_id,))
        if row is None:
            raise EngineError("UNKNOWN_RUN", run_id)
        return row

    def runs(self):
        return self.store.all("SELECT * FROM runs ORDER BY started_epoch DESC")

    def approvals(self, run_id: str | None = None, status: str | None = None):
        sql, args = "SELECT * FROM approvals WHERE 1=1", []
        if run_id:
            sql += " AND run_id=?"
            args.append(run_id)
        if status:
            sql += " AND status=?"
            args.append(status)
        return self.store.all(sql + " ORDER BY requested_epoch", tuple(args))

    def _person(self, person_id: str, allowed: dict) -> str:
        if person_id not in allowed:
            raise EngineError("WRONG_ACTOR", f"{person_id!r} is not permitted to do this")
        return person_id

    # ------------------------------------------------------------------ runs
    def start_run(self, adapter_id: str, started_by: str) -> str:
        with self.lock:
            self._person(started_by, {**self.operators, **self.approvers})
            adapter = self.adapters.get(adapter_id)
            if adapter is None:
                raise EngineError("ADAPTER_NOT_APPROVED", adapter_id)
            if adapter.descriptor.kind == "local-model":
                try:
                    adapter.discover()
                except AdapterError as exc:
                    raise EngineError(exc.code, exc.detail) from None
            run_id = "run-" + uuid.uuid4().hex[:12]
            t, ts = self.now()
            with self.store.transaction() as tx:
                tx.execute(
                    "INSERT INTO runs(run_id, adapter_id, cursor, steps_used, status, started_at, started_epoch) "
                    "VALUES (?, ?, 0, 0, 'running', ?, ?)",
                    (run_id, adapter_id, ts, t),
                )
                tx.append(ts, "run.started", run_id, None, {
                    "started_by": started_by,
                    "scenario_id": self.scenario["scenario_id"],
                    "scenario_hash": self.scenario_hash,
                    "policy_id": self.policy.policy_id,
                    "policy_version": self.policy.version,
                    "policy_hash": self.policy.hash,
                    "engine_version": __version__,
                })
                tx.append(ts, "adapter.selected", run_id, None, {"adapter": adapter.descriptor.to_record(), "by": started_by})
            return run_id

    def switch_adapter(self, run_id: str, adapter_id: str, actor: str):
        with self.lock:
            self._person(actor, {**self.operators, **self.approvers})
            run = self.run(run_id)
            _, ts = self.now()
            adapter = self.adapters.get(adapter_id)
            if adapter is None:
                with self.store.transaction() as tx:
                    tx.append(ts, "adapter.change_rejected", run_id, None, {
                        "requested": str(adapter_id)[:64], "by": actor, "reason": "ADAPTER_NOT_APPROVED"})
                raise EngineError("ADAPTER_NOT_APPROVED", adapter_id)
            if adapter_id == run["adapter_id"]:
                raise EngineError("ADAPTER_UNCHANGED", adapter_id)
            if adapter.descriptor.kind == "local-model":
                try:
                    adapter.discover()
                except AdapterError as exc:
                    raise EngineError(exc.code, exc.detail) from None
            with self.store.transaction() as tx:
                tx.execute("UPDATE runs SET adapter_id=? WHERE run_id=?", (adapter_id, run_id))
                tx.append(ts, "adapter.changed", run_id, None, {
                    "from": run["adapter_id"],
                    "to": adapter.descriptor.to_record(),
                    "by": actor,
                    "evidence_head_before_change": self.store.head(),
                })

    def next_intent(self, run_id: str):
        """Which scenario intent the agent works on next: (index, from_retry) or None."""
        run = self.run(run_id)
        retry = json.loads(run["retry_json"])
        for idx in retry:
            latest = self.store.one(
                "SELECT * FROM approvals WHERE run_id=? AND intent_index=? ORDER BY requested_epoch DESC LIMIT 1",
                (run_id, idx),
            )
            if latest is None or latest["status"] != "pending" or self.clock() >= latest["expires_epoch"]:
                return idx, True
        if run["cursor"] < len(self.scenario["intents"]):
            return run["cursor"], False
        return None

    def next_step(self, run_id: str) -> dict:
        """Ask the run's adapter for its next proposal and submit it through the gate."""
        with self.lock:
            run = self.run(run_id)
            if run["status"] != "running":
                return {"kind": "run_" + run["status"]}
            choice = self.next_intent(run_id)
            if choice is None:
                retry = json.loads(run["retry_json"])
                if retry:
                    return {"kind": "waiting_for_approval"}
                _, ts = self.now()
                with self.store.transaction() as tx:
                    tx.execute("UPDATE runs SET status='completed' WHERE run_id=?", (run_id,))
                    tx.append(ts, "run.completed", run_id, None, {"steps_used": run["steps_used"]})
                return {"kind": "run_completed"}
            idx, from_retry = choice
            adapter = self.adapters.get(run["adapter_id"])
            if adapter is None:
                raise EngineError("ADAPTER_NOT_AVAILABLE", run["adapter_id"])
            intent = self.scenario["intents"][idx]
            try:
                raw = adapter.propose(idx, intent)
            except AdapterError as exc:
                _, ts = self.now()
                with self.store.transaction() as tx:
                    tx.append(ts, "adapter.error", run_id, None, {
                        "adapter_id": run["adapter_id"], "intent_index": idx, "code": exc.code, "detail": exc.detail[:200]})
                return {"kind": "adapter_error", "code": exc.code, "intent_index": idx}

            def update_run(tx, result: SubmitResult):
                retry = [i for i in json.loads(self.run(run_id)["retry_json"]) if i != idx]
                cursor = run["cursor"]
                if result.reason_code not in ("BLOCK_STOPPED", "BLOCK_EVIDENCE_UNAVAILABLE"):
                    if not from_retry:
                        cursor += 1
                    if result.outcome == ESCALATE:
                        retry.append(idx)
                elif from_retry:
                    retry.append(idx)
                tx.execute("UPDATE runs SET cursor=?, retry_json=? WHERE run_id=?", (cursor, json.dumps(retry), run_id))

            result = self.submit(run_id, raw, intent_index=idx, on_decided=update_run)
            return {"kind": "proposal", "intent_index": idx, "retry": from_retry, "result": result}

    # ------------------------------------------------------------------ the gate path
    def _approval_state(self, run_id: str, proposal: Proposal, now: float):
        """Return (state, row, maintenance) for approvals bound to this exact action."""
        rows = self.store.all(
            "SELECT * FROM approvals WHERE run_id=? AND action_hash=? ORDER BY requested_epoch DESC",
            (run_id, proposal.action_hash),
        )
        maintenance = []  # (new_status, row, reason) to apply inside the decision transaction
        valid = pending = rejected = None
        for row in rows:
            status = row["status"]
            if status in ("pending", "approved") and now >= row["expires_epoch"]:
                maintenance.append(("expired", row, "TTL_ELAPSED"))
                continue
            if status == "approved" and (row["policy_version"] != self.policy.version or row["policy_hash"] != self.policy.hash):
                maintenance.append(("invalidated", row, "POLICY_CHANGED"))
                continue
            if status == "approved" and valid is None:
                valid = row
            elif status == "pending" and pending is None:
                pending = row
            elif status == "rejected" and rejected is None:
                rejected = row
        if valid is not None:
            return "valid", valid, maintenance
        if rejected is not None:
            return "rejected", rejected, maintenance
        if pending is not None:
            return "pending", pending, maintenance
        return "none", None, maintenance

    def submit(self, run_id: str, raw, intent_index: int | None = None, on_decided=None) -> SubmitResult:
        """Validate, decide, record and (only if allowed) execute one proposed action."""
        with self.lock:
            run = self.run(run_id)
            if run["status"] != "running":
                raise EngineError("RUN_NOT_RUNNING", run["status"])
            adapter = self.adapters.get(run["adapter_id"])
            adapter_version = adapter.descriptor.version if adapter else "unavailable"
            now, ts = self.now()
            correlation_id = uuid.uuid4().hex
            actor = f"agent:{run['adapter_id']}"
            proposal, error = None, None
            try:
                action, target, params, rationale = validate_agent_output(raw)
                proposal = Proposal(
                    run_id=run_id, correlation_id=correlation_id, actor=actor,
                    adapter_id=run["adapter_id"], adapter_version=adapter_version,
                    policy_version=self.policy.version, action=action, target=target,
                    params=params, rationale=rationale,
                )
            except ProposalError as exc:
                error = exc

            state, approval_row, maintenance = "none", None, []
            if proposal is not None and self.policy.requires_approval(proposal.action):
                state, approval_row, maintenance = self._approval_state(run_id, proposal, now)
            ctx = GateContext(stopped=self.stopped, steps_used=run["steps_used"], approval_state=state)
            decision: Decision = decide(proposal, error, ctx, self.policy)
            result = SubmitResult(correlation_id, decision.outcome, decision.reason_code, decision.rule_id, decision.detail)

            planned = None
            if decision.outcome == ALLOW:
                planned = self.sandbox.planned_artifact(proposal.action, proposal.target, correlation_id)
            try:
                with self.store.transaction() as tx:
                    for new_status, row, why in maintenance:
                        tx.execute("UPDATE approvals SET status=? WHERE approval_id=?", (new_status, row["approval_id"]))
                        tx.append(ts, f"approval.{new_status}", run_id, row["correlation_id"], {
                            "approval_id": row["approval_id"], "reason": why})
                    if proposal is not None:
                        rec = proposal.to_record()
                        rec["valid"] = True
                        rec["intent_index"] = intent_index
                    else:
                        rec = {"valid": False, "error_code": error.code, "error_detail": error.detail[:200],
                               "submitted": summarise_rejected(raw), "actor": actor,
                               "adapter_id": run["adapter_id"], "intent_index": intent_index}
                    tx.append(ts, "action.proposed", run_id, correlation_id, rec)
                    tx.append(ts, "policy.decided", run_id, correlation_id, {
                        **decision.to_record(),
                        "policy_id": self.policy.policy_id,
                        "policy_version": self.policy.version,
                        "policy_hash": self.policy.hash,
                        "action_hash": proposal.action_hash if proposal else None,
                        "gate_context": {"stopped": ctx.stopped, "steps_used": ctx.steps_used,
                                         "approval_state": ctx.approval_state},
                    })
                    tx.execute("UPDATE runs SET steps_used=steps_used+1 WHERE run_id=?", (run_id,))
                    if decision.reason_code == "ESCALATE_APPROVAL_REQUIRED":
                        approval_id = "apr-" + secrets.token_urlsafe(12)
                        expires = now + self.policy.approval_ttl
                        tx.execute(
                            "INSERT INTO approvals(approval_id, run_id, correlation_id, intent_index, action_hash, actor, "
                            "policy_version, policy_hash, proposal, status, requested_at, requested_epoch, expires_epoch) "
                            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?, ?)",
                            (approval_id, run_id, correlation_id, intent_index, proposal.action_hash, actor,
                             self.policy.version, self.policy.hash, json.dumps(proposal.to_record()), ts, now, expires),
                        )
                        tx.append(ts, "approval.requested", run_id, correlation_id, {
                            "approval_id": approval_id, "action_hash": proposal.action_hash,
                            "policy_version": self.policy.version, "expires_at": iso_utc(expires),
                            "eligible_approvers": sorted(self.approvers)})
                        result.approval_id = approval_id
                    elif decision.reason_code == "ESCALATE_PENDING_APPROVAL":
                        result.approval_id = approval_row["approval_id"]
                    elif decision.reason_code == "BLOCK_REJECTED_BY_APPROVER":
                        result.approval_id = approval_row["approval_id"]
                    if decision.outcome == ALLOW:
                        if decision.reason_code == "ALLOW_APPROVED":
                            tx.execute(
                                "UPDATE approvals SET status='consumed', consumed_correlation_id=? WHERE approval_id=? AND status='approved'",
                                (correlation_id, approval_row["approval_id"]),
                            )
                            tx.append(ts, "approval.consumed", run_id, correlation_id, {
                                "approval_id": approval_row["approval_id"],
                                "approved_by": approval_row["decided_by"],
                                "requested_correlation_id": approval_row["correlation_id"],
                                "action_hash": proposal.action_hash})
                            result.approval_id = approval_row["approval_id"]
                        tx.append(ts, "execution.authorized", run_id, correlation_id, {
                            "action": proposal.action, "target": proposal.target,
                            "planned_artifact": planned, "action_hash": proposal.action_hash})
                    if on_decided is not None:
                        on_decided(tx, result)
            except EvidenceUnavailable as exc:
                # Nothing was committed and nothing will run.
                return SubmitResult(correlation_id, BLOCK, "BLOCK_EVIDENCE_UNAVAILABLE", "GATE-EVIDENCE",
                                    str(exc)[:120], recorded=False)

            if decision.outcome != ALLOW:
                return result

            # Side effect happens only after the authorisation is durably recorded.
            _, ts2 = self.now()
            try:
                outcome = self.sandbox.execute(proposal.action, proposal.target, proposal.params, correlation_id, ts2)
                event, payload = "execution.completed", {"action": proposal.action, "result": outcome}
                result.execution = outcome
            except ExecutionError as exc:
                event, payload = "execution.failed", {"action": proposal.action, "code": exc.code, "detail": exc.detail[:200]}
                result.execution = {"error": exc.code}
            try:
                with self.store.transaction() as tx:
                    tx.append(ts2, event, run_id, correlation_id, payload)
            except EvidenceUnavailable:
                result.warnings.append("OUTCOME_NOT_RECORDED: will be reconciled at next start")
            return result

    # ------------------------------------------------------------------ approvals
    def decide_approval(self, approval_id: str, approver: str, decision: str, note: str = "") -> str:
        """approve | reject | revoke. Only named approvers; the agent can never decide."""
        if decision not in ("approve", "reject", "revoke"):
            raise EngineError("BAD_DECISION", decision)
        note = (note or "")[:200]
        with self.lock:
            row = self.store.one("SELECT * FROM approvals WHERE approval_id=?", (approval_id,))
            if row is None:
                raise EngineError("UNKNOWN_APPROVAL", approval_id)
            now, ts = self.now()

            def refuse(code: str):
                with self.store.transaction() as tx:
                    tx.append(ts, "approval.denied", row["run_id"], row["correlation_id"], {
                        "approval_id": approval_id, "attempted_by": str(approver)[:64],
                        "attempted_decision": decision, "reason": code})
                raise EngineError(code, approval_id)

            if approver not in self.approvers:
                refuse("WRONG_ACTOR")
            if approver == row["actor"]:
                refuse("SELF_APPROVAL")
            status = row["status"]
            expired = now >= row["expires_epoch"]
            if expired and status in ("pending", "approved"):
                with self.store.transaction() as tx:
                    tx.execute("UPDATE approvals SET status='expired' WHERE approval_id=?", (approval_id,))
                    tx.append(ts, "approval.expired", row["run_id"], row["correlation_id"], {
                        "approval_id": approval_id, "reason": "TTL_ELAPSED"})
                raise EngineError("APPROVAL_EXPIRED", approval_id)
            if decision in ("approve", "reject") and status != "pending":
                refuse("NOT_PENDING")
            if decision == "revoke" and status not in ("pending", "approved"):
                refuse("NOT_REVOCABLE")
            new_status = {"approve": "approved", "reject": "rejected", "revoke": "revoked"}[decision]
            event = {"approve": "approval.granted", "reject": "approval.rejected", "revoke": "approval.revoked"}[decision]
            with self.store.transaction() as tx:
                tx.execute(
                    "UPDATE approvals SET status=?, decided_by=?, decided_at=?, note=? WHERE approval_id=?",
                    (new_status, approver, ts, note, approval_id),
                )
                tx.append(ts, event, row["run_id"], row["correlation_id"], {
                    "approval_id": approval_id, "approver": approver, "action_hash": row["action_hash"],
                    "policy_version": row["policy_version"], "note": note,
                    "previous_status": status})
            return new_status

    # ------------------------------------------------------------------ stop / restart
    def stop(self, actor: str, reason: str) -> bool:
        with self.lock:
            self._person(actor, {**self.operators, **self.approvers})
            if self.stopped:
                return False
            t, ts = self.now()
            with self.store.transaction() as tx:
                tx.set_control("stopped", "1")
                tx.set_control("stopped_epoch", repr(t))
                tx.append(ts, "control.stopped", None, None, {"by": actor, "reason": (reason or "")[:200],
                                                                "scope": "all new actions in this installation"})
            return True

    def restart(self, actor: str, reason: str) -> bool:
        with self.lock:
            self._person(actor, {**self.operators, **self.approvers})
            if not self.stopped:
                return False
            _, ts = self.now()
            with self.store.transaction() as tx:
                tx.set_control("stopped", "0")
                tx.append(ts, "control.restarted", None, None, {"by": actor, "reason": (reason or "")[:200]})
            return True

    # ------------------------------------------------------------------ recovery
    def reconcile(self):
        """Find authorised executions with no recorded outcome (e.g. after a crash) and record what is found."""
        with self.lock:
            records = self.store.evidence()
            authorized = {r["correlation_id"]: r for r in records if r["type"] == "execution.authorized"}
            closed = {r["correlation_id"] for r in records
                      if r["type"] in ("execution.completed", "execution.failed", "recovery.reconciled")}
            open_ids = [cid for cid in authorized if cid not in closed]
            if not open_ids:
                return []
            _, ts = self.now()
            found = []
            with self.store.transaction() as tx:
                for cid in open_ids:
                    rec = authorized[cid]
                    planned = rec["payload"].get("planned_artifact")
                    digest = self.sandbox.artifact_sha256(planned) if planned else None
                    finding = {"planned_artifact": planned,
                               "artifact_present": digest is not None, "artifact_sha256": digest,
                               "note": "Outcome was not recorded at execution time; this is the state found at restart."}
                    tx.append(ts, "recovery.reconciled", rec["run_id"], cid, finding)
                    found.append(cid)
            return found

    # ------------------------------------------------------------------ checkpoints
    def checkpoint(self, issued_by: str) -> dict:
        with self.lock:
            self._person(issued_by, {**self.operators, **self.approvers})
            head = self.store.head()
            _, ts = self.now()
            cp = {"format": "fbd-sovai-checkpoint/1", "seq": head["seq"], "hash": head["hash"],
                  "issued_at": ts, "issued_by": issued_by,
                  "instructions": "Keep this file somewhere the evidence store cannot reach (another device, "
                                  "a printed copy, an email to yourself). It lets you detect later rewriting "
                                  "or truncation of the log up to this point."}
            with self.store.transaction() as tx:
                tx.append(ts, "checkpoint.issued", None, None, {"seq": head["seq"], "hash": head["hash"], "by": issued_by})
            out = self.data_dir / "checkpoints"
            out.mkdir(exist_ok=True)
            (out / f"checkpoint-{head['seq']:06d}.json").write_text(json.dumps(cp, indent=2) + "\n", encoding="utf-8", newline="\n")
            return cp

    def latest_checkpoint(self) -> dict | None:
        folder = self.data_dir / "checkpoints"
        files = sorted(folder.glob("checkpoint-*.json")) if folder.exists() else []
        return json.loads(files[-1].read_text(encoding="utf-8")) if files else None
