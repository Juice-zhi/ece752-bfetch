"""Executable fault witnesses for process, publication, restart and coverage boundaries."""
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import manifest
import runner


class RunnerChecks(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.assets = self.root / "assets"
        self.results = self.root / "results"
        self.traces = manifest.collect_traces(manifest.REPO / "cbp2025/sample_traces", "sample-int", self.assets)

    def matrix(self, inject="", periods=(0,)):
        worker = self.root / "test-worker"
        fixture = (HERE / "fixtures/simulator.py").read_text()
        worker.write_text("#!/usr/bin/python3\n" + inject + "\n" + fixture)
        build = manifest.demo_build(self.assets, worker)
        configs = [dict(prefetch="bfetch", predictor="oracle", retry_period=n) for n in periods]
        plan = manifest.make_plan("sample-int", self.traces, configs, build)
        matrix = self.root / (plan["campaign_id"] + ".json")
        manifest.publish_json(matrix, plan)
        return matrix, plan

    def cmd(self, matrix, *options):
        return [sys.executable, HERE / "runner.py", "run", matrix, self.results,
                "--assets", self.assets, "--workers", "1", "--timeout", "30", *options]

    def cli(self, matrix, *options):
        return subprocess.run(self.cmd(matrix, *options), capture_output=True, text=True, timeout=60)

    def test_bounded_processes_and_verified_resume(self):
        events = self.root / "events"
        # Advisory appends shorter than one filesystem block record intervals for separate PIDs.
        code = f"""
import atexit, os, time
def mark(kind):
    with open({str(events)!r}, 'a') as log:
        print(time.monotonic_ns(), os.getpid(), kind, file=log)
mark('start')
atexit.register(mark, 'end')
time.sleep(.3)
"""
        matrix, plan = self.matrix(code, (0, 1, 4, 64))
        launched = self.cli(matrix, "--workers", "2")
        self.assertEqual(launched.returncode, 0, launched.stdout + launched.stderr)
        active, started, peak = set(), set(), 0
        before = events.read_text()
        for _, pid, kind in sorted(line.split() for line in before.splitlines()):
            if kind == "start":
                self.assertNotIn(pid, started)
                active.add(pid)
                started.add(pid)
            else:
                active.remove(pid)
            peak = max(peak, len(active))
        self.assertEqual((len(active), len(started), peak), (0, 4, 2))
        self.assertTrue(runner.coverage(plan, self.results, self.assets)["complete"])
        self.assertEqual(self.cli(matrix, "--workers", "2").returncode, 0)
        self.assertEqual(before, events.read_text())
        (self.results / "runs" / "foreign").mkdir()
        summary = runner.coverage(plan, self.results, self.assets)
        self.assertFalse(summary["complete"])
        self.assertEqual(summary["unexpected"], ["runs/foreign"])

    def test_validation_pass_verifies_each_asset_once_and_detects_changes(self):
        _, plan = self.matrix(periods=(0, 64))
        for run in plan["runs"]:
            self.assertEqual(runner.run_one(run, self.assets, self.results, 30)[0], "valid")
        for _ in range(2):
            with patch.object(runner, "sha256_file", wraps=manifest.sha256_file) as hash_file:
                evidence = {}
                self.assertTrue(runner.coverage(plan, self.results, self.assets, evidence=evidence)["complete"])
                self.assertEqual(set(evidence), {r["run_id"] for r in plan["runs"]})
                self.assertEqual(sum(call.args[0].parent == self.assets for call in hash_file.call_args_list), 2)
        with self.assertRaisesRegex(ValueError, "asset changed"):
            with runner.validation_pass():
                self.assertEqual(runner.inspect_run(plan["runs"][0], self.results, self.assets)[0], "valid")
                (self.assets / plan["runs"][0]["build"]["sha256"]).chmod(0o600)

    def test_nonzero_zero_completed_and_orphan_temp(self):
        switch = self.root / "inject"
        switch.touch()
        matrix, plan = self.matrix(f"from pathlib import Path\nif Path({str(switch)!r}).exists(): raise SystemExit(17)")
        run = plan["runs"][0]
        self.assertEqual(runner.inspect_run(run, self.results, self.assets)[0], "missing")
        base = self.results / "runs" / run["run_id"]
        base.mkdir(parents=True)
        (base / ".tmp").write_text("IPC=3\n")
        self.assertEqual(runner.inspect_run(run, self.results, self.assets)[0], "incomplete")
        launched = self.cli(matrix)
        self.assertNotEqual(launched.returncode, 0)
        self.assertEqual(json.loads(launched.stdout)["states"][run["run_id"]], "failed")
        self.assertIn("exit 17", launched.stdout)
        switch.unlink()
        self.assertEqual(self.cli(matrix).returncode, 0)
        self.assertEqual(len(list((base / "attempts").iterdir())), 2)

    def test_empty_stdout_and_nonfinite_timeout(self):
        matrix, plan = self.matrix("raise SystemExit(0)")
        self.assertNotEqual(self.cli(matrix).returncode, 0)
        self.assertEqual(runner.inspect_run(plan["runs"][0], self.results, self.assets)[0], "invalid")
        self.assertNotEqual(self.cli(matrix, "--timeout", "nan").returncode, 0)

    def test_timeout_and_two_driver_lock(self):
        flag = self.root / "started"
        matrix, plan = self.matrix(f"from pathlib import Path\nimport time\nPath({str(flag)!r}).touch()\ntime.sleep(5)")
        run = plan["runs"][0]
        with subprocess.Popen(self.cmd(matrix, "--timeout", "1.5"),
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE) as owner:
            self.wait_marker(flag)
            competing = self.cli(matrix)
            self.assertNotEqual(competing.returncode, 0)
            self.assertEqual(json.loads(competing.stdout)["states"][run["run_id"]], "incomplete")
            stdout, stderr = owner.communicate(timeout=10)
            self.assertNotEqual(owner.returncode, 0, stderr)
            self.assertIn(b"timeout", stdout)
        self.assertEqual(len(list((self.results / "runs" / run["run_id"] / "attempts").iterdir())), 1)

    def wait_marker(self, marker):
        end = time.monotonic() + 10
        while not marker.exists():
            if time.monotonic() >= end:
                self.fail("fixture did not enter simulator")
            time.sleep(.02)

    def check_interrupt(self, sig):
        flag = self.root / "started"
        matrix, plan = self.matrix(f"""
import os, time
from pathlib import Path
flag = Path({str(flag)!r})
if not flag.exists():
    flag.write_text(str(os.getpid()))
    time.sleep(60)
""")
        with subprocess.Popen(self.cmd(matrix), stdout=subprocess.DEVNULL,
                              env={**os.environ, "TMPDIR": str(self.root)}) as driver:
            self.wait_marker(flag)
            os.kill(driver.pid, sig)
            self.assertNotEqual(driver.wait(timeout=10), 0)
        state = runner.inspect_run(plan["runs"][0], self.results, self.assets)[0]
        self.assertIn(state, {"incomplete", "failed"})
        self.assertEqual(self.cli(matrix).returncode, 0)
        procstat = Path("/proc") / flag.read_text() / "stat"
        self.assertTrue(not procstat.exists() or procstat.read_text().split()[2] == "Z")

    def test_sigterm(self):
        self.check_interrupt(signal.SIGTERM)

    def test_sigkill(self):
        self.check_interrupt(signal.SIGKILL)

    def test_stale_digests_receipts_and_cross_configuration(self):
        matrix, plan = self.matrix(periods=(0, 64))
        first, other = plan["runs"]
        self.assertEqual(runner.run_one(first, self.assets, self.results, 30)[0], "valid")
        self.assertFalse(runner.coverage(plan, self.results, self.assets)["complete"])
        self.assertEqual(runner.inspect_run(other, self.results, self.assets)[0], "missing")
        base = self.results / "runs" / first["run_id"]
        pointer = base / "current.json"
        current = json.loads(pointer.read_bytes())
        attempt = base / "attempts" / current["attempt_id"]
        for path in (attempt / "stdout", attempt / "stderr", attempt / "run.json",
                     attempt / "receipt.json", self.assets / first["trace"]["sha256"],
                     self.assets / first["build"]["sha256"]):
            with self.subTest(path=path.name):
                original = path.read_bytes()
                path.chmod(0o600)
                path.write_bytes(bytes([original[0] ^ 1]) + original[1:] if original else b"X")
                self.assertEqual(runner.inspect_run(first, self.results, self.assets)[0], "invalid")
                path.write_bytes(original)
        # Re-seal corrupt metadata; acceptance must independently check semantics.
        meta = attempt / "receipt.json"
        original = meta.read_bytes()
        for changed in ({"argv": ["other", "trace"]}, {"exit_code": 17}, {"exit_code": False},
                        {"build_sha256": "0" * 64}, {"trace_sha256": "1" * 64}):
            with self.subTest(changed=changed):
                payload = manifest.canonical({**json.loads(original), **changed})
                meta.write_bytes(payload)
                pointer.write_bytes(manifest.canonical({**current, "receipt_sha256": hashlib.sha256(payload).hexdigest()}))
                self.assertEqual(runner.inspect_run(first, self.results, self.assets)[0], "invalid")
        self.assertNotEqual(self.cli(matrix, "--workers", "0").returncode, 0)

    def test_independent_conflicting_returns_poison_coverage(self):
        _, plan = self.matrix("import os, sys\nprint(os.getpid(), file=sys.stderr)")
        run = plan["runs"][0]
        for name in ("incoming-A", "incoming-B"):
            self.assertEqual(runner.run_one(run, self.assets, self.root / name, 30)[0], "valid")
        for _ in range(2):
            self.assertEqual(runner.import_one(run, self.root / "incoming-A", self.results, self.assets)[0], "valid")
        receipt, _ = runner.accepted(run, self.results, self.assets)
        src = self.results / "runs" / run["run_id"] / "attempts" / receipt["attempt_id"] / "imported-receipt.json"
        old = src.read_bytes()
        src.write_bytes(old + b"!")
        self.assertEqual(runner.inspect_run(run, self.results, self.assets)[0], "invalid")
        src.write_bytes(old)
        self.assertEqual(runner.import_one(run, self.root / "incoming-B", self.results, self.assets)[0], "invalid")
        self.assertFalse(runner.coverage(plan, self.results, self.assets)["complete"])
        self.assertEqual(runner.run_one(run, self.assets, self.results, 30)[0], "invalid")


if __name__ == "__main__":
    unittest.main()
