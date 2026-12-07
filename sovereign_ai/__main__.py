# SPDX-License-Identifier: Apache-2.0
"""Command-line interface.

    python -m sovereign_ai serve                  # open http://127.0.0.1:8765
    python -m sovereign_ai demo                   # run the whole workflow headless, export and verify
    python -m sovereign_ai export --out DIR
    python -m sovereign_ai checkpoint --out FILE
    python -m sovereign_ai verify BUNDLE [--checkpoint FILE]
    python -m sovereign_ai reconstruct BUNDLE [--correlation ID | --run ID]
    python -m sovereign_ai inventory
"""
from __future__ import annotations

import argparse
import ipaddress
import json
import sys
import time
from pathlib import Path

from . import __version__

DEFAULT_DATA = "data"


def _engine(args):
    from .engine import Engine

    return Engine(Path(args.data_dir))


def cmd_serve(args) -> int:
    from .web import make_server

    try:
        loopback = ipaddress.ip_address(args.host).is_loopback
    except ValueError:
        loopback = args.host == "localhost"
    if not loopback and not args.container:
        print("Refusing to listen on a non-loopback address. This preview is for one computer only.", file=sys.stderr)
        return 2
    engine = _engine(args)
    server = make_server(engine, args.host, args.port)
    port = server.server_address[1]
    print(f"FairByDesign Sovereign AI Infrastructure — Developer Preview {__version__}")
    print(f"Open http://127.0.0.1:{port}/  (data directory: {Path(args.data_dir).resolve()})")
    print("Press Ctrl+C to stop the server.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        engine.close()
    return 0


def cmd_demo(args) -> int:
    """The full scenario without a browser: what a reviewer can run in one command."""
    from .exporter import export_bundle
    from .verify import format_report, verify_bundle

    eng = _engine(args)
    run_id = eng.start_run(args.adapter, "op-demo")
    print(f"run {run_id} with adapter {args.adapter} (simulated agent unless 'ollama-local')")

    def show(res):
        if res["kind"] == "proposal":
            r = res["result"]
            print(f"  request {res['intent_index'] + 1}{' (retry)' if res['retry'] else ''}: {r.outcome:<8} {r.reason_code}"
                  + (f"  -> {r.execution.get('artifact', 'read-only')}" if r.execution and 'error' not in r.execution else "")
                  + (f"  -> execution failed: {r.execution['error']}" if r.execution and 'error' in r.execution else "")
                  + (f"  ({r.detail})" if r.reason_code == "BLOCK_MALFORMED" else "")
                  + (f"  approval {r.approval_id}" if r.approval_id and r.outcome == 'ESCALATE' else ""))
            return r
        print(f"  {res['kind']}")
        return None

    pending = []
    for _ in range(len(eng.scenario["intents"])):
        r = show(eng.next_step(run_id))
        if r and r.outcome == "ESCALATE":
            pending.append(r.approval_id)
    for approval_id in pending:
        status = eng.decide_approval(approval_id, "appr-amara", "approve", "Demo approval")
        print(f"  human decision: appr-amara {status} {approval_id}")
    while True:
        res = eng.next_step(run_id)
        show(res)
        if res["kind"] in ("run_completed", "waiting_for_approval", "adapter_error"):
            break
    cp = eng.checkpoint("op-demo")
    cp_path = Path(args.data_dir) / "checkpoints" / f"checkpoint-{cp['seq']:06d}.json"
    bundle = export_bundle(eng, "op-demo")
    print(f"exported {bundle}")
    report = verify_bundle(bundle, cp)
    print(format_report(report))
    print(f"\nVerify independently:\n  python sovereign_ai/verify.py \"{bundle}\" --checkpoint \"{cp_path}\"")
    eng.close()
    return 0 if report.ok else 1


def cmd_export(args) -> int:
    from .exporter import export_bundle

    eng = _engine(args)
    bundle = export_bundle(eng, args.actor, Path(args.out) if args.out else None)
    print(bundle)
    return 0


def cmd_checkpoint(args) -> int:
    eng = _engine(args)
    cp = eng.checkpoint(args.actor)
    text = json.dumps(cp, indent=2) + "\n"
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8", newline="\n")
        print(f"checkpoint written to {args.out}: keep it outside the data directory")
    else:
        print(text)
    return 0


def cmd_verify(args) -> int:
    from .verify import main as verify_main

    argv = [args.bundle] + (["--checkpoint", args.checkpoint] if args.checkpoint else []) + (["--json"] if args.json else [])
    return verify_main(argv)


def cmd_reconstruct(args) -> int:
    from .verify import reconstruct

    t0 = time.perf_counter()
    recs = reconstruct(Path(args.bundle), args.correlation, args.run)
    elapsed_ms = (time.perf_counter() - t0) * 1000
    for r in recs:
        p = r["payload"]
        key = p.get("reason_code") or p.get("action") or p.get("approval_id") or p.get("by") or ""
        print(f"{r['seq']:>5}  {r['ts']}  {r['type']:<22} {key}")
    print(f"{len(recs)} records reconstructed in {elapsed_ms:.1f} ms (wall clock, this machine)")
    return 0 if recs else 1


def cmd_inventory(args) -> int:
    from .exporter import build_inventory

    print(json.dumps(build_inventory(_engine(args)), indent=2))
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="python -m sovereign_ai",
                                     description="FairByDesign Sovereign AI Infrastructure — Developer Preview")
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="cmd", required=True)

    def with_data(p):
        p.add_argument("--data-dir", default=DEFAULT_DATA, help="where evidence and sandbox files live (default: ./data)")
        return p

    p = with_data(sub.add_parser("serve", help="start the local web application"))
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--container", action="store_true", help=argparse.SUPPRESS)
    p.set_defaults(func=cmd_serve)

    p = with_data(sub.add_parser("demo", help="run the whole workflow headless, then export and verify"))
    p.add_argument("--adapter", default="fixture-alpha")
    p.set_defaults(func=cmd_demo)

    p = with_data(sub.add_parser("export", help="export an evidence bundle"))
    p.add_argument("--out")
    p.add_argument("--actor", default="op-demo")
    p.set_defaults(func=cmd_export)

    p = with_data(sub.add_parser("checkpoint", help="issue a trusted checkpoint of the evidence head"))
    p.add_argument("--out")
    p.add_argument("--actor", default="op-demo")
    p.set_defaults(func=cmd_checkpoint)

    p = sub.add_parser("verify", help="verify an evidence bundle (same as sovereign_ai/verify.py)")
    p.add_argument("bundle")
    p.add_argument("--checkpoint")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_verify)

    p = sub.add_parser("reconstruct", help="print the timeline of a bundle, one action or one run")
    p.add_argument("bundle")
    p.add_argument("--correlation")
    p.add_argument("--run")
    p.set_defaults(func=cmd_reconstruct)

    p = with_data(sub.add_parser("inventory", help="print declared and discovered dependencies"))
    p.set_defaults(func=cmd_inventory)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
