"""
End-to-end checks on every trace folder listed in tests/datasets.json.

Each folder is run through the whole pipeline in its own process
(tests/dataset_check.py), in a temporary directory, in parallel. Then:

  - the pipeline finishes without error
  - the exported FSM accepts every input trace
  - every abstraction level, expanded back to messages, still matches the
    original traces
  - folders with a reference model: same language as the reference
  - the FSM is no larger than max_states

Set RIMC_SKIP_DATASETS=1 to skip these (unit tests only).
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHECK = os.path.join(ROOT, "tests", "dataset_check.py")

with open(os.path.join(ROOT, "tests", "datasets.json"), encoding="utf-8") as f:
    DATASETS = json.load(f)["datasets"]


def run_check(entry, workdir):
    args = [sys.executable, CHECK, os.path.join(ROOT, entry["folder"])]
    if "reference" in entry:
        args.append(os.path.join(ROOT, entry["reference"]))

    proc = subprocess.run(
        args, cwd=workdir, capture_output=True, text=True, timeout=600
    )
    lines = proc.stdout.strip().splitlines()
    if proc.returncode != 0 or not lines:
        return None, (proc.stderr.strip().splitlines() or ["no output"])[-1]
    return json.loads(lines[-1]), None


@unittest.skipIf(os.environ.get("RIMC_SKIP_DATASETS"), "RIMC_SKIP_DATASETS set")
class DatasetTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        jobs = []
        for k, entry in enumerate(DATASETS):
            workdir = os.path.join(cls.tmp.name, str(k))
            os.makedirs(workdir)
            jobs.append((entry, workdir))

        with ThreadPoolExecutor(max_workers=os.cpu_count() or 4) as pool:
            results = list(pool.map(lambda job: run_check(*job), jobs))

        cls.results = {
            entry["folder"]: result
            for (entry, _), result in zip(jobs, results)
        }

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def check_each(self, check):
        """Run check(entry, report) per dataset as a subtest."""
        for entry in DATASETS:
            report, error = self.results[entry["folder"]]
            with self.subTest(dataset=entry["folder"]):
                if report is None:
                    self.skipTest(f"pipeline failed: {error}")
                check(entry, report)

    def test_pipeline_runs(self):
        for entry in DATASETS:
            report, error = self.results[entry["folder"]]
            with self.subTest(dataset=entry["folder"]):
                self.assertIsNotNone(report, error)

    def test_fsm_accepts_all_traces(self):
        def check(entry, report):
            self.assertEqual(
                report["rejected"], [],
                f"{len(report['rejected'])} of {report['traces']} "
                f"traces rejected",
            )
        self.check_each(check)

    def test_levels_reproduce_traces(self):
        def check(entry, report):
            self.assertEqual(
                report["broken_levels"], [],
                "(level, trace) pairs that no longer match their trace",
            )
        self.check_each(check)

    def test_reference_models_match(self):
        def check(entry, report):
            if "reference" in entry:
                self.assertTrue(
                    report["reference_equal"],
                    report.get("reference_counterexample"),
                )
        self.check_each(check)

    def test_no_state_growth(self):
        def check(entry, report):
            self.assertLessEqual(
                report["states"], entry["max_states"],
                "FSM grew; if intended, raise max_states in datasets.json",
            )
        self.check_each(check)


if __name__ == "__main__":
    unittest.main()
