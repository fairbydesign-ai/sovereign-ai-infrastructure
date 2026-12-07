# SPDX-License-Identifier: Apache-2.0
"""Portable evidence bundles, dependency inventory and tamper demonstrations.

A bundle is a plain directory (and a .zip of it) in open formats: JSONL, JSON and CSV, plus a
manifest of SHA-256 hashes and a copy of the standalone verifier. It holds no credentials, and the
preview only ever processes synthetic data and fictional roles.
"""
from __future__ import annotations

import csv
import io
import json
import platform
import shutil
import sqlite3
import subprocess
import sys
import zipfile
from pathlib import Path

from . import __version__
from .canonical import GENESIS_HASH, canonical_bytes, canonical_hash, sha256_hex

BUNDLE_FORMAT = "fbd-sovai-evidence-bundle/1"
REPO_ROOT = Path(__file__).resolve().parent.parent


def git_commit() -> str | None:
    try:
        out = subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, capture_output=True, text=True, timeout=5)
        return out.stdout.strip() or None if out.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        return None


def build_inventory(engine) -> dict:
    """Declared dependencies (from config) and discovered ones (observed at runtime), kept apart."""
    used = []
    for rec in engine.store.evidence():
        if rec["type"] == "adapter.selected":
            used.append(rec["payload"]["adapter"])
        elif rec["type"] == "adapter.changed":
            used.append(rec["payload"]["to"])
    seen, adapters_used = set(), []
    for a in used:
        key = (a["id"], json.dumps(a.get("provenance"), sort_keys=True))
        if key not in seen:
            seen.add(key)
            adapters_used.append(a)
    return {
        "declared": engine.declared_dependencies,
        "discovered": {
            "engine_version": __version__,
            "python": platform.python_version(),
            "python_implementation": platform.python_implementation(),
            "sqlite": sqlite3.sqlite_version,
            "platform": platform.platform(terse=True),
            "git_commit": git_commit(),
            "policy": {"id": engine.policy.policy_id, "version": engine.policy.version, "sha256": engine.policy.hash},
            "scenario": {"id": engine.scenario["scenario_id"], "sha256": engine.scenario_hash},
            "approved_adapters": [a.descriptor.to_record() for a in engine.adapters.values()],
            "adapters_used_in_evidence": adapters_used,
            "third_party_python_packages_loaded": sorted(
                name for name in sys.modules
                if "." not in name and name not in sys.stdlib_module_names and name not in ("sovereign_ai", "__main__")
            ),
        },
        "limitations": [
            "Declared entries come from sovereign_ai/config/dependencies.json and are maintained by hand.",
            "Discovered entries are what this process observed. They do not include the operating system, "
            "browser, hardware or anything outside this Python process.",
            "This is not a complete software bill of materials or a supply-chain attestation.",
        ],
    }


def _timeline_csv(lines: list[str]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(["seq", "ts", "type", "run_id", "correlation_id", "summary", "hash"])
    for line in lines:
        rec = json.loads(line)
        p = rec["payload"]
        summary = p.get("reason_code") or p.get("action") or p.get("approval_id") or p.get("by") or ""
        writer.writerow([rec["seq"], rec["ts"], rec["type"], rec["run_id"] or "", rec["correlation_id"] or "",
                         summary, rec["hash"]])
    return buf.getvalue()


def write_manifest(bundle: Path, extra: dict | None = None):
    files = {}
    for path in sorted(bundle.iterdir()):
        if path.is_file() and path.name != "manifest.json":
            data = path.read_bytes()
            files[path.name] = {"sha256": sha256_hex(data), "bytes": len(data)}
    lines = [ln for ln in (bundle / "evidence.jsonl").read_text(encoding="utf-8").split("\n") if ln]
    last = json.loads(lines[-1]) if lines else {"seq": 0, "hash": GENESIS_HASH}
    old = {}
    if (bundle / "manifest.json").exists():
        old = json.loads((bundle / "manifest.json").read_text(encoding="utf-8"))
    manifest = {**old, **(extra or {}), "format": BUNDLE_FORMAT, "files": files,
                "head": {"seq": last["seq"], "hash": last["hash"]}, "event_count": len(lines)}
    (bundle / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    return manifest


VERIFY_TXT = """FairByDesign Sovereign AI Infrastructure - evidence bundle
==========================================================

Everything here is in open formats:
  evidence.jsonl     hash-chained evidence records, one canonical JSON object per line
  timeline.csv       the same records as a table, for reading
  approvals.json     approval requests and decisions
  policy.json        the policy that was in force (its SHA-256 is in every decision record)
  scenario.json      the synthetic scenario; people.json lists the fictional roles
  dependencies.json  declared and discovered dependencies
  manifest.json      SHA-256 of every file, and the head of the hash chain
  verify.py          a copy of the standalone verifier (standard-library Python only)

To verify, use a verifier you trust, ideally the one from the public repository, not only this copy:

  python verify.py <this folder>
  python verify.py <this folder> --checkpoint <checkpoint you kept elsewhere>

Without a checkpoint kept outside the evidence store, deleting the newest records or rewriting the
whole log cannot be detected. Data in this preview is synthetic and roles are fictional.
"""


def export_bundle(engine, issued_by: str, out_dir: Path | None = None) -> Path:
    with engine.lock:
        engine._person(issued_by, {**engine.operators, **engine.approvers})
        _, ts = engine.now()
        bundle_id = "bundle-" + ts.replace(":", "").replace("-", "").replace(".", "")[:15] + f"-{engine.store.head()['seq'] + 1:06d}"
        with engine.store.transaction() as tx:
            tx.append(ts, "export.created", None, None, {"bundle_id": bundle_id, "by": issued_by,
                                                        "format": BUNDLE_FORMAT})
        lines = engine.store.evidence_lines()
        approvals = [dict(row) for row in engine.approvals()]
        for a in approvals:
            a["proposal"] = json.loads(a["proposal"])
        inventory = build_inventory(engine)
    root = Path(out_dir) if out_dir else engine.data_dir / "exports"
    bundle = root / bundle_id
    bundle.mkdir(parents=True, exist_ok=False)
    (bundle / "evidence.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    (bundle / "timeline.csv").write_text(_timeline_csv(lines), encoding="utf-8", newline="\n")
    (bundle / "approvals.json").write_text(json.dumps(approvals, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    (bundle / "policy.json").write_text(json.dumps(engine.policy.data, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    (bundle / "scenario.json").write_text(json.dumps(engine.scenario, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    (bundle / "people.json").write_text(json.dumps(engine.people, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    (bundle / "dependencies.json").write_text(json.dumps(inventory, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    shutil.copyfile(Path(__file__).with_name("verify.py"), bundle / "verify.py")
    (bundle / "VERIFY.txt").write_text(VERIFY_TXT, encoding="utf-8", newline="\n")
    write_manifest(bundle, {"bundle_id": bundle_id, "created_at": ts, "created_by": issued_by,
                            "engine_version": __version__, "git_commit": inventory["discovered"]["git_commit"],
                            "policy_sha256": engine.policy.hash})
    zip_path = root / f"{bundle_id}.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(bundle.iterdir()):
            zf.write(path, f"{bundle_id}/{path.name}")
    return bundle


# --------------------------------------------------------------------------- tamper demonstrations
def _read(bundle: Path) -> list[dict]:
    return [json.loads(ln) for ln in (bundle / "evidence.jsonl").read_text(encoding="utf-8").split("\n") if ln]


def _write(bundle: Path, records: list[dict], rechain: bool = False):
    if rechain:
        prev = GENESIS_HASH
        for i, rec in enumerate(records, start=1):
            rec.pop("hash", None)
            rec["seq"], rec["prev_hash"] = i, prev
            rec["hash"] = canonical_hash(rec)
            prev = rec["hash"]
    text = "\n".join(canonical_bytes(r).decode("utf-8") for r in records) + "\n"
    (bundle / "evidence.jsonl").write_text(text, encoding="utf-8", newline="\n")
    write_manifest(bundle)  # the simulated attacker also updates the manifest


def tamper_copy(bundle: Path, kind: str, dest: Path) -> Path:
    """Copy a bundle and apply one kind of tampering, as an attacker who can edit files would."""
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(bundle, dest)
    records = _read(dest)
    target = next((r for r in records if r["type"] == "policy.decided" and r["payload"]["outcome"] == "BLOCK"), records[len(records) // 2])
    idx = records.index(target)
    if kind == "modify_record":
        target["payload"]["outcome"] = "ALLOW"  # turn a block into an allow without fixing the hash
        _write(dest, records)
    elif kind == "delete_record":
        del records[idx]
        _write(dest, records)
    elif kind == "truncate_tail":
        _write(dest, records[: max(1, len(records) - 3)])
    elif kind == "rewrite_chain":
        target["payload"]["outcome"] = "ALLOW"
        _write(dest, records, rechain=True)
    else:
        raise ValueError(kind)
    return dest


TAMPER_KINDS = {
    "modify_record": "Change one record (turn a BLOCK into an ALLOW) without fixing its hash",
    "delete_record": "Delete one record from the middle of the log",
    "truncate_tail": "Delete the three newest records",
    "rewrite_chain": "Change one record and recompute every hash after it (full rewrite)",
}
