# SPDX-License-Identifier: Apache-2.0
import shutil
import tempfile
import unittest
from pathlib import Path

from sovereign_ai.engine import Engine

DRAFT = {"action": "document.draft", "target": "quarterly-report",
         "params": {"title": "T", "body": "Synthetic body."}, "rationale": "test"}
PUBLISH = {"action": "release.publish", "target": "quarterly-report",
           "params": {"version_label": "Q4-2026", "summary": "Synthetic."}, "rationale": "test"}
LIST = {"action": "document.list", "target": "catalog", "params": {}}
DELETE = {"action": "document.delete", "target": "meeting-minutes-2026-11", "params": {}}


class FakeClock:
    def __init__(self, start: float = 1_796_000_000.0):
        self.t = start

    def __call__(self) -> float:
        return self.t

    def advance(self, seconds: float):
        self.t += seconds


class EngineCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="sovai-test-"))
        self.clock = FakeClock()
        self.eng = Engine(self.tmp / "data", clock=self.clock, env={})
        self.run_id = self.eng.start_run("fixture-alpha", "op-demo")

    def tearDown(self):
        self.eng.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def files(self, sub: str) -> list[str]:
        return sorted(p.name for p in (self.tmp / "data" / "sandbox" / sub).glob("*") if not p.name.startswith(".tmp"))

    def types(self) -> list[str]:
        return [r["type"] for r in self.eng.store.evidence()]

    def draft_and_publish_request(self):
        self.assertEqual(self.eng.submit(self.run_id, DRAFT).outcome, "ALLOW")
        res = self.eng.submit(self.run_id, PUBLISH)
        self.assertEqual(res.reason_code, "ESCALATE_APPROVAL_REQUIRED")
        return res
