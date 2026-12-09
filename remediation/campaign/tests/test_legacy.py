"""Checkpoint regressions through the actual inherited readers and driver entry points."""
import gzip
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))
import check_retry_traces
import main_summary
from parse_logs import parse
import retry_archive


class LegacyBoundary(unittest.TestCase):
    def test_concatenation_and_full_window(self):
        oracle = (ROOT / "results/main_v2/bf_oracle/infra/infra_8_trace.log").read_text()
        off = (ROOT / "results/main_v5/bf_oracle/infra/infra_5_trace.log").read_text()
        self.assertEqual(parse(oracle)["instructions"], parse(off)["instructions"])
        for bad in (oracle + off, oracle.replace("EOF\n", ""), oracle[:oracle.rfind(" Read ")],
                    oracle.replace("IPC          = 1.4653", "IPC          = 1.4654")):
            with self.subTest(length=len(bad)), self.assertRaises(ValueError):
                parse(bad)

    def test_unversioned_rerun_directory_cannot_claim_fresh_pairs(self):
        with self.assertRaisesRegex(ValueError, "validated receipts"):
            retry_archive.compare_rerun([], ROOT / "results")
        cmd = [sys.executable, ROOT / "scripts/retry_archive.py", "--compare-rerun", ROOT / "results"]
        proc = subprocess.run(cmd, capture_output=True)
        self.assertNotEqual(proc.returncode, 0)
        self.assertEqual(proc.stdout, b"")

    def test_stored_argv_and_exit_are_checked_independently(self):
        with gzip.open(ROOT / "results/retry_sample/native-revised.jsonl.gz", "rt") as stream:
            original = list(map(json.loads, stream))
        for field, invalid in (("argv", ["wrong", "wrong.gz"]), ("exit_code", 17), ("exit_code", False)):
            with self.subTest(field=field), tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "changed.gz"
                rows = original.copy()
                rows[1] = {**rows[1], field: invalid}
                with gzip.open(path, "wt") as output:
                    for row in rows:
                        print(json.dumps(row), file=output)
                with self.assertRaises(ValueError):
                    check_retry_traces.read_rows(path)

    def test_both_legacy_csvs_missing_the_same_workload(self):
        baseline = main_summary.load(ROOT / "results/round1/runs.csv")
        main = main_summary.load(ROOT / "results/main_v1/runs.csv")
        key = next(iter(baseline))
        del baseline[key], main[key]
        with self.assertRaisesRegex(ValueError, "roster"):
            main_summary.build_rows(baseline, main, None)

    def test_old_driver_fails_closed_on_legacy_tag_and_no_input(self):
        for args in ([], ["2", "v5", "probe=64"]):
            command = ["bash", ROOT / "scripts/run_main.sh", *args]
            self.assertNotEqual(subprocess.run(command, capture_output=True).returncode, 0)

    def test_legacy_sweeps_require_a_new_plan(self):
        for script in (ROOT / "scripts").glob("run_*.sh"):
            if script.name == "run_main.sh":
                continue
            with self.subTest(script=script.name):
                self.assertEqual(subprocess.run(["bash", script], capture_output=True).returncode, 64)


if __name__ == "__main__":
    unittest.main()
