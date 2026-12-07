# SPDX-License-Identifier: Apache-2.0
"""Export, standalone verification, reconstruction and tampering."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

from sovereign_ai.exporter import export_bundle, tamper_copy
from sovereign_ai.verify import reconstruct, verify_bundle

from .helpers import DELETE, DRAFT, PUBLISH, EngineCase


class ExportVerify(EngineCase):
    def setUp(self):
        super().setUp()
        self.eng.submit(self.run_id, DRAFT)
        self.eng.submit(self.run_id, DELETE)
        req = self.eng.submit(self.run_id, PUBLISH)
        self.eng.decide_approval(req.approval_id, "appr-amara", "approve")
        self.eng.submit(self.run_id, PUBLISH)
        self.cp = self.eng.checkpoint("op-demo")
        self.bundle = export_bundle(self.eng, "op-demo")

    def codes(self, report):
        return {f["code"] for f in report.failures}

    def test_bundle_contents_and_pass(self):
        names = {p.name for p in self.bundle.iterdir()}
        self.assertTrue({"evidence.jsonl", "timeline.csv", "approvals.json", "policy.json", "dependencies.json",
                         "manifest.json", "verify.py", "VERIFY.txt", "scenario.json", "people.json"} <= names)
        rep = verify_bundle(self.bundle, self.cp)
        self.assertTrue(rep.ok, rep.failures)
        with zipfile.ZipFile(str(self.bundle) + ".zip") as zf:
            self.assertIn(f"{self.bundle.name}/evidence.jsonl", zf.namelist())

    def test_bundle_files_use_lf_line_endings(self):
        for path in self.bundle.iterdir():
            self.assertNotIn(b"\r", path.read_bytes(), path.name)

    def test_no_secrets_in_bundle(self):
        text = "".join(p.read_text(encoding="utf-8") for p in self.bundle.iterdir() if p.suffix in (".json", ".jsonl", ".csv"))
        for needle in ("password", "api_key", "secret_key", "token=", "BEGIN PRIVATE KEY"):
            self.assertNotIn(needle, text.lower() if needle.islower() else text)

    def test_standalone_verifier_runs_alone(self):
        isolated = Path(tempfile.mkdtemp(prefix="sovai-iso-"))
        try:
            shutil.copy(Path(__file__).resolve().parent.parent / "sovereign_ai" / "verify.py", isolated / "verify.py")
            cp_file = isolated / "cp.json"
            cp_file.write_text(json.dumps(self.cp), encoding="utf-8")
            out = subprocess.run([sys.executable, "-I", str(isolated / "verify.py"), str(self.bundle), "--checkpoint",
                                  str(cp_file)], capture_output=True, text=True, cwd=isolated)
            self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
            self.assertIn("RESULT: PASS", out.stdout)
        finally:
            shutil.rmtree(isolated, ignore_errors=True)

    def test_modified_record_detected(self):
        copy = tamper_copy(self.bundle, "modify_record", self.tmp / "t1")
        self.assertIn("RECORD_HASH_MISMATCH", self.codes(verify_bundle(copy)))

    def test_deleted_record_detected(self):
        copy = tamper_copy(self.bundle, "delete_record", self.tmp / "t2")
        codes = self.codes(verify_bundle(copy))
        self.assertTrue({"SEQUENCE_GAP", "PREV_HASH_MISMATCH"} <= codes, codes)

    def test_truncation_needs_checkpoint(self):
        copy = tamper_copy(self.bundle, "truncate_tail", self.tmp / "t3")
        chain_codes = {"RECORD_HASH_MISMATCH", "SEQUENCE_GAP", "PREV_HASH_MISMATCH", "HEAD_MISMATCH"}
        # Documented limitation: the chain itself stays consistent after truncation. (Workflow rules may
        # still notice if the cut removes an execution outcome, but that is incidental.)
        self.assertFalse(chain_codes & self.codes(verify_bundle(copy)))
        late_cp = {"seq": self.eng.store.head()["seq"], "hash": self.eng.store.head()["hash"]}
        self.assertIn("CHECKPOINT_NOT_FOUND", self.codes(verify_bundle(copy, late_cp)))

    def test_full_rewrite_needs_checkpoint(self):
        copy = tamper_copy(self.bundle, "rewrite_chain", self.tmp / "t4")
        self.assertTrue(verify_bundle(copy).ok)  # documented limitation
        self.assertIn("CHECKPOINT_HASH_MISMATCH", self.codes(verify_bundle(copy, self.cp)))

    def test_file_changed_without_manifest_update(self):
        (self.bundle / "policy.json").write_text("{}", encoding="utf-8")
        self.assertIn("MANIFEST_FILE_HASH_MISMATCH", self.codes(verify_bundle(self.bundle)))

    def test_semantic_rule_execution_without_allow(self):
        lines = (self.bundle / "evidence.jsonl").read_text(encoding="utf-8").splitlines()
        recs = [json.loads(x) for x in lines]
        for r in recs:  # forge: turn the first ALLOW decision into BLOCK and re-chain consistently
            if r["type"] == "policy.decided" and r["payload"]["outcome"] == "ALLOW":
                r["payload"]["outcome"] = "BLOCK"
                break
        from sovereign_ai.exporter import _write
        _write(self.bundle, recs, rechain=True)
        self.assertIn("EXECUTION_WITHOUT_ALLOW", self.codes(verify_bundle(self.bundle)))

    def test_reconstruct_one_action(self):
        corr = next(r["correlation_id"] for r in self.eng.store.evidence() if r["type"] == "approval.consumed")
        types = [r["type"] for r in reconstruct(self.bundle, correlation_id=corr)]
        self.assertEqual(types, ["action.proposed", "policy.decided", "approval.consumed", "execution.authorized",
                                 "execution.completed"])


class Cli(unittest.TestCase):
    def test_demo_command_end_to_end(self):
        tmp = Path(tempfile.mkdtemp(prefix="sovai-cli-"))
        try:
            root = Path(__file__).resolve().parent.parent
            out = subprocess.run([sys.executable, "-m", "sovereign_ai", "demo", "--data-dir", str(tmp)],
                                 capture_output=True, text=True, cwd=root, timeout=120)
            self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
            self.assertIn("ALLOW_APPROVED", out.stdout)
            self.assertIn("RESULT: PASS", out.stdout)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
