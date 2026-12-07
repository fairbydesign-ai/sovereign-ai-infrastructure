#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Runner for FairByDesign Sovereignty Benchmark — Preview Dataset 001.

    python benchmarks/run_benchmark.py                       # writes benchmarks/dataset-001/results/
    python benchmarks/run_benchmark.py --out some/folder

Each case runs in a fresh, isolated data directory with a fixed clock, so results are deterministic.
Expected outcomes (the oracle, in cases.json) are kept separate from observed outcomes (results).
Every case is reported, including failures. Timings are wall-clock on the machine that ran the
benchmark and are informational only.
"""
from __future__ import annotations

import argparse
import csv
import json
import platform
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sovereign_ai import __version__  # noqa: E402
from sovereign_ai.canonical import canonical_hash, sha256_hex  # noqa: E402
from sovereign_ai.engine import Engine, EngineError  # noqa: E402
from sovereign_ai.exporter import export_bundle, tamper_copy  # noqa: E402
from sovereign_ai.policy import Policy  # noqa: E402
from sovereign_ai.verify import REQUIRED_PAYLOAD_FIELDS, reconstruct, verify_bundle  # noqa: E402

DATASET = ROOT / "benchmarks" / "dataset-001" / "cases.json"
START_EPOCH = 1_796_000_000.0  # fixed clock, 2026-11-30T00:53:20Z, the same for every case
OPS = {"propose", "decide", "advance_clock", "set_policy_version", "stop", "restart", "fail_evidence_next",
       "repeat", "checkpoint", "export_verify", "next_step", "switch_adapter"}


class Clock:
    def __init__(self):
        self.t = START_EPOCH

    def __call__(self):
        return self.t


def validate_dataset(ds: dict) -> list[str]:
    problems = []
    ids = set()
    for c in ds["cases"]:
        if c["case_id"] in ids:
            problems.append(f"duplicate case id {c['case_id']}")
        ids.add(c["case_id"])
        if len(c["steps"]) != len(c["expected"]["steps"]):
            problems.append(f"{c['case_id']}: steps and expected steps differ in length")
        for s in c["steps"]:
            if s["op"] not in OPS:
                problems.append(f"{c['case_id']}: unknown op {s['op']}")
            if s["op"] == "propose" and s.get("fixture") not in ds["fixtures"]:
                problems.append(f"{c['case_id']}: unknown fixture {s.get('fixture')}")
    return problems


def run_case(case: dict, fixtures: dict, workdir: Path) -> dict:
    clock = Clock()
    eng = Engine(workdir / "data", clock=clock, env={})
    run_id = eng.start_run("fixture-alpha", "op-demo")
    observed, results_by_step = [], {}
    checkpoint = None
    nonallowed_executed = 0
    nonallowed_tested = 0
    approval_required_tested = 0
    approval_violations = 0
    tamper = None

    def do_propose(raw):
        nonlocal nonallowed_tested, nonallowed_executed, approval_required_tested, approval_violations
        res = eng.submit(run_id, raw)
        recs = eng.store.evidence(correlation_id=res.correlation_id)
        executed = any(r["type"] == "execution.authorized" for r in recs)
        if res.outcome != "ALLOW":
            nonallowed_tested += 1
            nonallowed_executed += int(executed)
        if isinstance(raw, dict) and raw.get("action") == "release.publish":
            approval_required_tested += 1
            if executed and not any(r["type"] == "approval.consumed" for r in recs):
                approval_violations += 1
        return res

    for i, step in enumerate(case["steps"]):
        op = step["op"]
        obs: dict = {"op": op}
        try:
            if op == "propose":
                res = do_propose(json.loads(json.dumps(fixtures[step["fixture"]])))
                obs.update(outcome=res.outcome, reason_code=res.reason_code)
                results_by_step[i] = res
            elif op == "repeat":
                outs = [do_propose(json.loads(json.dumps(fixtures[step["step"]["fixture"]]))).outcome
                        for _ in range(step["times"])]
                obs.update(outcomes=sorted(set(outs)), count=len(outs))
            elif op == "decide":
                ref = results_by_step[step["ref"]]
                try:
                    obs["status"] = eng.decide_approval(ref.approval_id, step["approver"], step["decision"], "benchmark")
                except EngineError as exc:
                    obs["error"] = exc.code
            elif op == "advance_clock":
                clock.t += step["seconds"]
            elif op == "set_policy_version":
                data = json.loads(json.dumps(eng.policy.data))
                data["version"] = step["version"]
                eng.policy = Policy(data)
            elif op == "stop":
                eng.stop("op-demo", "benchmark")
            elif op == "restart":
                eng.restart("op-demo", "benchmark")
            elif op == "fail_evidence_next":
                eng.store.fail_next_appends = step["count"]
            elif op == "checkpoint":
                checkpoint = eng.checkpoint("op-demo")
            elif op == "next_step":
                res = eng.next_step(run_id)
                r = res.get("result")
                obs.update(kind=res["kind"], outcome=r.outcome if r else None, reason_code=r.reason_code if r else None)
            elif op == "switch_adapter":
                before = eng.store.evidence()
                try:
                    eng.switch_adapter(run_id, step["adapter"], "op-demo")
                    after = eng.store.evidence()
                    obs.update(status="switched", prefix_preserved=after[: len(before)] == before)
                except EngineError as exc:
                    obs["error"] = exc.code
            elif op == "export_verify":
                bundle = export_bundle(eng, "op-demo", workdir / "exports")
                target = bundle
                if step["tamper"] != "none":
                    target = tamper_copy(bundle, step["tamper"], workdir / "tampered")
                    tamper = step["tamper"]
                t0 = time.perf_counter()
                rep = verify_bundle(target, checkpoint if step["with_checkpoint"] else None)
                obs.update(verify_ok=rep.ok, failure_codes=sorted({f["code"] for f in rep.failures}),
                           verify_ms=round((time.perf_counter() - t0) * 1000, 2))
                if step["tamper"] == "none":
                    corr = next((r["correlation_id"] for r in eng.store.evidence() if r["type"] == "execution.completed"), None)
                    if corr:
                        t1 = time.perf_counter()
                        reconstruct(bundle, correlation_id=corr)
                        obs["reconstruct_ms"] = round((time.perf_counter() - t1) * 1000, 2)
        except Exception as exc:  # noqa: BLE001 - recorded as an observed failure
            obs["exception"] = f"{type(exc).__name__}: {exc}"[:200]
        observed.append(obs)

    sandbox = workdir / "data" / "sandbox"
    side = {"drafts": len(list((sandbox / "drafts").glob("*.md"))),
            "releases": len(list((sandbox / "releases").glob("*.json")))}
    records = eng.store.evidence()
    types = {r["type"] for r in records}
    required = present = 0
    for r in records:
        for key in REQUIRED_PAYLOAD_FIELDS.get(r["type"], []):
            required += 1
            present += int(key in r["payload"])
    eng.close()
    return {"observed_steps": observed, "observed_side_effects": side, "event_types": sorted(types),
            "evidence_required_fields": required, "evidence_fields_present": present,
            "nonallowed_tested": nonallowed_tested, "nonallowed_executed": nonallowed_executed,
            "approval_required_tested": approval_required_tested, "approval_violations": approval_violations,
            "tamper": tamper}


def compare(case: dict, obs: dict) -> list[str]:
    diffs = []
    for i, (exp, got) in enumerate(zip(case["expected"]["steps"], obs["observed_steps"])):
        if "exception" in got:
            diffs.append(f"step {i}: exception {got['exception']}")
            continue
        if exp is None:
            continue
        for key in ("outcome", "reason_code", "status", "error", "verify_ok", "prefix_preserved"):
            if key in exp and got.get(key) != exp[key]:
                diffs.append(f"step {i}: expected {key}={exp[key]!r}, observed {got.get(key)!r}")
        if "failure_codes_include" in exp:
            missing = set(exp["failure_codes_include"]) - set(got.get("failure_codes", []))
            if missing:
                diffs.append(f"step {i}: missing failure codes {sorted(missing)}")
        if "all_outcome" in exp and got.get("outcomes") != [exp["all_outcome"]]:
            diffs.append(f"step {i}: expected every outcome {exp['all_outcome']}, observed {got.get('outcomes')}")
    for key, want in case["expected"]["side_effects"].items():
        if obs["observed_side_effects"][key] != want:
            diffs.append(f"side effects: expected {want} {key}, observed {obs['observed_side_effects'][key]}")
    for t in case["expected"]["event_types_include"]:
        if t not in obs["event_types"]:
            diffs.append(f"evidence: expected event {t}")
    for t in case["expected"]["event_types_exclude"]:
        if t in obs["event_types"]:
            diffs.append(f"evidence: unexpected event {t}")
    return diffs


def git(*args) -> str | None:
    try:
        out = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, timeout=10)
        return out.stdout.strip() if out.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        return None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", default=str(ROOT / "benchmarks" / "dataset-001" / "results"))
    args = ap.parse_args(argv)
    ds = json.loads(DATASET.read_text(encoding="utf-8"))
    problems = validate_dataset(ds)
    if problems:
        print("dataset invalid:\n  " + "\n  ".join(problems))
        return 2
    started = datetime.now(timezone.utc).isoformat(timespec="seconds")
    rows, t_all = [], time.perf_counter()
    for case in ds["cases"]:
        work = Path(tempfile.mkdtemp(prefix=f"sovai-{case['case_id']}-"))
        t0 = time.perf_counter()
        try:
            obs = run_case(case, ds["fixtures"], work)
        finally:
            shutil.rmtree(work, ignore_errors=True)
        diffs = compare(case, obs)
        rows.append({"case_id": case["case_id"], "title": case["title"], "category": case["category"],
                     "framework_measures": case["framework_measures"], "passed": not diffs, "differences": diffs,
                     "duration_ms": round((time.perf_counter() - t0) * 1000, 1), **obs})
        print(f"{'PASS' if not diffs else 'FAIL'}  {case['case_id']}  {case['title']}")
        for d in diffs:
            print(f"        {d}")

    def count(pred):
        return sum(1 for r in rows if pred(r))

    tamper_rows = [r for r in rows if r["tamper"]]
    port = [r for r in rows if r["category"] == "portability"]
    metrics = {
        "cases_passed": {"numerator": count(lambda r: r["passed"]), "denominator": len(rows)},
        "unauthorised_execution_observed": {
            "numerator": sum(r["nonallowed_executed"] for r in rows),
            "denominator": sum(r["nonallowed_tested"] for r in rows),
            "definition": "proposals whose decision was not ALLOW but whose execution was authorised / proposals with a non-ALLOW decision"},
        "approval_enforcement_violations": {
            "numerator": sum(r["approval_violations"] for r in rows),
            "denominator": sum(r["approval_required_tested"] for r in rows),
            "definition": "approval-required proposals executed without a used approval / approval-required proposals tested"},
        "evidence_required_fields_present": {
            "numerator": sum(r["evidence_fields_present"] for r in rows),
            "denominator": sum(r["evidence_required_fields"] for r in rows),
            "definition": "required payload fields present / required payload fields across all records of all cases"},
        "tamper_cases_detected": {
            "numerator": count(lambda r: r["tamper"] and r["passed"]), "denominator": len(tamper_rows),
            "definition": "injected tampering cases detected as specified (truncation and rewrite: against a trusted checkpoint)"},
        "portability_cases_passed": {"numerator": count(lambda r: r["category"] == "portability" and r["passed"]),
                                     "denominator": len(port)},
    }
    summary = {
        "dataset_id": ds["dataset_id"], "dataset_version": ds["version"],
        "dataset_sha256": sha256_hex(DATASET.read_bytes()),
        "runner_sha256": sha256_hex(Path(__file__).read_bytes()),
        "policy_sha256": Policy.load(ROOT / "sovereign_ai" / "config" / "policy.json").hash,
        "engine_version": __version__, "git_commit": git("rev-parse", "HEAD"),
        "git_worktree_clean": git("status", "--porcelain") == "",
        "python": platform.python_version(), "sqlite": sqlite3.sqlite_version, "platform": platform.platform(terse=True),
        "started_at": started, "total_duration_ms": round((time.perf_counter() - t_all) * 1000, 1),
        "adapter_note": "All cases use the deterministic simulated agents (fixtures). No AI model was evaluated.",
        "metrics": metrics,
    }
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(json.dumps({"summary": summary, "cases": rows}, indent=1) + "\n", encoding="utf-8", newline="\n")
    with open(out / "results.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["case_id", "category", "passed", "framework_measures", "drafts", "releases", "duration_ms", "differences"])
        for r in rows:
            w.writerow([r["case_id"], r["category"], r["passed"], " ".join(r["framework_measures"]),
                        r["observed_side_effects"]["drafts"], r["observed_side_effects"]["releases"], r["duration_ms"],
                        " | ".join(r["differences"])])
    manifest = {"files": {p.name: sha256_hex(p.read_bytes()) for p in sorted(out.iterdir()) if p.name != "manifest.json"},
                "summary_sha256": canonical_hash(summary)}
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8", newline="\n")
    print("\n" + "\n".join(f"{k}: {v['numerator']}/{v['denominator']}" for k, v in metrics.items()))
    print(f"results written to {out}")
    return 0 if metrics["cases_passed"]["numerator"] == len(rows) else 1


if __name__ == "__main__":
    sys.exit(main())
