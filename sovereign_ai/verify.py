#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Standalone verifier for FairByDesign Sovereign AI evidence bundles.

This file has no dependency on the rest of the project and uses only the Python standard library,
so a reviewer can copy it, read it (it is short) and run it on its own:

    python verify.py path/to/bundle            # integrity of the bundle and its hash chain
    python verify.py path/to/bundle --checkpoint my-checkpoint.json
    python verify.py path/to/bundle --json

What it proves, and what it does not:

* It detects changed, reordered, inserted or deleted records relative to the chain, and files that
  do not match the manifest.
* A hash chain is tamper-EVIDENT, not tamper-proof. Someone who can rewrite every record and the
  manifest can produce a new, internally consistent chain. Truncating the newest records also
  leaves a consistent chain. Both are detected only against a checkpoint (sequence number and hash)
  that you kept somewhere the attacker could not reach. Changes made after your latest checkpoint
  cannot be detected that way.
* It checks the semantic rules of the preview: no execution without an ALLOW decision, no approved
  execution without a named approver's grant, and an outcome for every authorised execution.

Exit code 0 means every check passed. Exit code 1 means at least one failure.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

GENESIS_HASH = "0" * 64
BUNDLE_FORMAT = "fbd-sovai-evidence-bundle/1"

REQUIRED_PAYLOAD_FIELDS = {
    "run.started": ["started_by", "policy_version", "policy_hash", "scenario_hash"],
    "adapter.selected": ["adapter"],
    "adapter.changed": ["from", "to", "by"],
    "action.proposed": ["valid", "actor"],
    "policy.decided": ["outcome", "reason_code", "rule_id", "policy_version", "policy_hash"],
    "approval.requested": ["approval_id", "action_hash", "expires_at"],
    "approval.granted": ["approval_id", "approver", "action_hash"],
    "approval.rejected": ["approval_id", "approver"],
    "approval.revoked": ["approval_id", "approver"],
    "approval.consumed": ["approval_id", "approved_by", "action_hash"],
    "approval.denied": ["approval_id", "attempted_by", "reason"],
    "execution.authorized": ["action", "target", "action_hash"],
    "execution.completed": ["action", "result"],
    "execution.failed": ["action", "code"],
    "control.stopped": ["by", "reason"],
    "control.restarted": ["by", "reason"],
}


def canonical_bytes(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class Report:
    def __init__(self):
        self.failures: list[dict] = []
        self.warnings: list[dict] = []
        self.checks: list[str] = []
        self.stats: dict = {}

    def fail(self, code: str, detail: str, seq=None):
        self.failures.append({"code": code, "detail": detail, "seq": seq})

    def warn(self, code: str, detail: str, seq=None):
        self.warnings.append({"code": code, "detail": detail, "seq": seq})

    @property
    def ok(self) -> bool:
        return not self.failures

    def to_dict(self) -> dict:
        return {"ok": self.ok, "failures": self.failures, "warnings": self.warnings,
                "checks": self.checks, "stats": self.stats}


def verify_chain(lines: list[str], report: Report) -> list[dict]:
    """Check each record's hash, its link to the previous record and contiguous sequence numbers."""
    records = []
    prev_hash, expected_seq = GENESIS_HASH, 1
    for lineno, line in enumerate(lines, start=1):
        try:
            rec = json.loads(line)
        except ValueError:
            report.fail("MALFORMED_LINE", f"line {lineno} is not JSON")
            continue
        if not isinstance(rec, dict) or "hash" not in rec or "seq" not in rec:
            report.fail("MALFORMED_LINE", f"line {lineno} is not an evidence record")
            continue
        seq = rec["seq"]
        if canonical_bytes(rec).decode("utf-8") != line:
            report.fail("NON_CANONICAL_RECORD", f"line {lineno} is not in canonical form", seq)
        claimed = rec.pop("hash")
        if sha256_hex(canonical_bytes(rec)) != claimed:
            report.fail("RECORD_HASH_MISMATCH", f"record {seq} does not match its hash (content changed)", seq)
        if seq != expected_seq:
            if isinstance(seq, int) and seq > expected_seq:
                report.fail("SEQUENCE_GAP", f"expected record {expected_seq}, found {seq} (records missing)", seq)
            else:
                report.fail("SEQUENCE_DISORDER", f"expected record {expected_seq}, found {seq}", seq)
        if rec.get("prev_hash") != prev_hash:
            report.fail("PREV_HASH_MISMATCH", f"record {seq} does not link to the record before it", seq)
        rec["hash"] = claimed
        records.append(rec)
        prev_hash = claimed
        expected_seq = (seq + 1) if isinstance(seq, int) else expected_seq + 1
    report.checks.append("hash chain: record hashes, links and sequence numbers")
    return records


def verify_checkpoint(records: list[dict], checkpoint: dict, report: Report):
    seq, digest = checkpoint.get("seq"), checkpoint.get("hash")
    report.checks.append(f"trusted checkpoint at record {seq}")
    if not isinstance(seq, int) or seq < 0:
        report.fail("CHECKPOINT_INVALID", "checkpoint has no valid sequence number")
        return
    if seq == 0:
        return
    match = next((r for r in records if r.get("seq") == seq), None)
    if match is None:
        report.fail("CHECKPOINT_NOT_FOUND", f"record {seq} from the checkpoint is missing (log truncated or replaced)")
    elif match.get("hash") != digest:
        report.fail("CHECKPOINT_HASH_MISMATCH", f"record {seq} differs from the checkpoint (log rewritten)", seq)


def verify_semantics(records: list[dict], report: Report):
    """Rules of the preview workflow that the evidence must show."""
    decided, granted, outcome = {}, {}, set()
    consumed = {}
    for rec in records:
        payload = rec.get("payload") or {}
        for key in REQUIRED_PAYLOAD_FIELDS.get(rec.get("type"), []):
            if key not in payload:
                report.fail("MISSING_REQUIRED_FIELD", f"{rec.get('type')} record {rec.get('seq')} lacks '{key}'", rec.get("seq"))
        for key in ("seq", "ts", "type", "prev_hash", "payload"):
            if key not in rec:
                report.fail("MISSING_REQUIRED_FIELD", f"record {rec.get('seq')} lacks '{key}'", rec.get("seq"))
        cid, kind = rec.get("correlation_id"), rec.get("type")
        if kind == "policy.decided":
            decided[cid] = payload
        elif kind == "approval.granted":
            granted[payload.get("approval_id")] = payload
        elif kind == "approval.consumed":
            consumed[cid] = payload
            if payload.get("approval_id") not in granted:
                report.fail("APPROVAL_USED_WITHOUT_GRANT", f"approval {payload.get('approval_id')} was used but never granted", rec.get("seq"))
        elif kind == "execution.authorized":
            dec = decided.get(cid)
            if dec is None or dec.get("outcome") != "ALLOW":
                report.fail("EXECUTION_WITHOUT_ALLOW", f"execution {cid} was not preceded by an ALLOW decision", rec.get("seq"))
            elif dec.get("reason_code") == "ALLOW_APPROVED" and cid not in consumed:
                report.fail("APPROVED_EXECUTION_WITHOUT_APPROVAL", f"execution {cid} claims approval but none was used", rec.get("seq"))
        elif kind in ("execution.completed", "execution.failed", "recovery.reconciled"):
            outcome.add(cid)
    authorized = [r for r in records if r.get("type") == "execution.authorized"]
    for rec in authorized:
        if rec.get("correlation_id") not in outcome:
            report.fail("EXECUTION_OUTCOME_MISSING", f"execution {rec.get('correlation_id')} has no recorded outcome", rec.get("seq"))
    prev_ts = ""
    for rec in records:
        ts = rec.get("ts", "")
        if isinstance(ts, str) and ts < prev_ts:
            report.warn("TIMESTAMP_REGRESSION", f"record {rec.get('seq')} is timestamped before the one above it", rec.get("seq"))
        prev_ts = ts if isinstance(ts, str) else prev_ts
    report.checks.append("workflow rules: decisions before execution, approvals before approved execution, outcomes recorded")
    report.stats["executions_authorized"] = len(authorized)


def verify_bundle(bundle: Path, checkpoint: dict | None = None) -> Report:
    bundle = Path(bundle)
    report = Report()
    manifest_path = bundle / "manifest.json"
    if not manifest_path.exists():
        report.fail("MANIFEST_MISSING", "manifest.json not found")
        return report
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except ValueError:
        report.fail("MANIFEST_MALFORMED", "manifest.json is not JSON")
        return report
    if manifest.get("format") != BUNDLE_FORMAT:
        report.fail("UNKNOWN_FORMAT", f"expected {BUNDLE_FORMAT}")
    for name, meta in sorted(manifest.get("files", {}).items()):
        path = bundle / name
        if "/" in name or "\\" in name or name.startswith("."):
            report.fail("MANIFEST_BAD_PATH", name)
            continue
        if not path.exists():
            report.fail("MANIFEST_FILE_MISSING", name)
            continue
        if sha256_hex(path.read_bytes()) != meta.get("sha256"):
            report.fail("MANIFEST_FILE_HASH_MISMATCH", f"{name} does not match the manifest")
    listed = set(manifest.get("files", {})) | {"manifest.json"}
    for extra in sorted(p.name for p in bundle.iterdir() if p.is_file() and p.name not in listed):
        report.warn("UNLISTED_FILE", extra)
    report.checks.append("manifest: every listed file present with the listed SHA-256")

    evidence_path = bundle / "evidence.jsonl"
    if not evidence_path.exists():
        report.fail("EVIDENCE_MISSING", "evidence.jsonl not found")
        return report
    lines = [ln for ln in evidence_path.read_text(encoding="utf-8").split("\n") if ln]
    records = verify_chain(lines, report)
    head = manifest.get("head", {})
    last = records[-1] if records else {"seq": 0, "hash": GENESIS_HASH}
    if head.get("seq") != last.get("seq") or head.get("hash") != last.get("hash"):
        report.fail("HEAD_MISMATCH", "the manifest's head does not match the last record")
    report.checks.append("manifest head matches the last record")
    if checkpoint is not None:
        verify_checkpoint(records, checkpoint, report)
    else:
        report.warn("NO_CHECKPOINT", "no trusted checkpoint given: truncation or a full rewrite cannot be detected")
    verify_semantics(records, report)
    report.stats.update({"records": len(records), "head_seq": last.get("seq"), "head_hash": last.get("hash")})
    return report


def reconstruct(bundle: Path, correlation_id: str | None = None, run_id: str | None = None) -> list[dict]:
    """Return the evidence timeline, optionally for one action (correlation id) or one run."""
    lines = [ln for ln in (Path(bundle) / "evidence.jsonl").read_text(encoding="utf-8").split("\n") if ln]
    out = []
    for line in lines:
        rec = json.loads(line)
        if correlation_id and rec.get("correlation_id") != correlation_id:
            continue
        if run_id and rec.get("run_id") != run_id:
            continue
        out.append(rec)
    return out


def format_report(report: Report) -> str:
    lines = ["RESULT: " + ("PASS" if report.ok else "FAIL")]
    lines += [f"  checked: {c}" for c in report.checks]
    lines += [f"  FAIL {f['code']}: {f['detail']}" for f in report.failures]
    lines += [f"  warn {w['code']}: {w['detail']}" for w in report.warnings]
    if report.stats:
        lines.append("  stats: " + ", ".join(f"{k}={v}" for k, v in report.stats.items()))
    return "\n".join(lines)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Verify a FairByDesign Sovereign AI evidence bundle.")
    parser.add_argument("bundle", help="path to an unpacked evidence bundle directory")
    parser.add_argument("--checkpoint", help="trusted checkpoint JSON kept outside the evidence store")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    args = parser.parse_args(argv)
    checkpoint = json.loads(Path(args.checkpoint).read_text(encoding="utf-8")) if args.checkpoint else None
    report = verify_bundle(Path(args.bundle), checkpoint)
    print(json.dumps(report.to_dict(), indent=2) if args.json else format_report(report))
    return 0 if report.ok else 1


if __name__ == "__main__":
    sys.exit(main())
