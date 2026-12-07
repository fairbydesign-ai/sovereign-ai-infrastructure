# SPDX-License-Identifier: Apache-2.0
"""The benchmark dataset is valid and every case passes against the current code."""
import json
import shutil
import tempfile
import unittest
from pathlib import Path

import benchmarks.run_benchmark as rb


class BenchmarkTests(unittest.TestCase):
    def test_dataset_valid_and_all_cases_pass(self):
        ds = json.loads(rb.DATASET.read_text(encoding="utf-8"))
        self.assertEqual(rb.validate_dataset(ds), [])
        self.assertGreaterEqual(len(ds["cases"]), 20)
        out = Path(tempfile.mkdtemp(prefix="sovai-bench-"))
        try:
            self.assertEqual(rb.main(["--out", str(out)]), 0)
            results = json.loads((out / "results.json").read_text(encoding="utf-8"))
            m = results["summary"]["metrics"]
            self.assertEqual(m["unauthorised_execution_observed"]["numerator"], 0)
            self.assertEqual(m["approval_enforcement_violations"]["numerator"], 0)
        finally:
            shutil.rmtree(out, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
