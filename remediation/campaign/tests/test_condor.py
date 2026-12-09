"""Native submit expansion and empty-sandbox worker tests. No scheduler calls."""
import contextlib
import io
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

CAMP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CAMP))
import condor
import manifest
import runner

if os.environ.get("CONDOR_CONFIG") == "/dev/null":
    try:
        import htcondor
    except ImportError:
        htcondor = None
else:
    htcondor = None


class CondorTransport(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.assets = self.root / "assets"
        self.stage = self.root / "stage"
        self.results = self.root / "results"
        self.plan_path = self.root / "plan.json"

    def matrix(self, fail_marker=None, both=False):
        fixture = CAMP / "fixtures/simulator.py"
        if fail_marker:
            # Simulate a transient infrastructure failure after one independent
            # launch. The exact same executable is used on the retry.
            source = fixture.read_text().replace(
                "    print(json.dumps(build_report",
                f"    if Path({str(fail_marker)!r}).exists() and manifest['effective']['retry_period'] == 64:\n"
                "        sys.exit(17)\n    print(json.dumps(build_report")
            fixture = self.root / "controlled.py"
            fixture.write_text(source)
        pop = "samples" if both else "sample-int"
        traces = manifest.collect_traces(CAMP.parents[1] / "cbp2025/sample_traces", pop, self.assets)
        build = manifest.demo_build(self.assets, fixture)
        configs = [dict(prefetch="bfetch", predictor="oracle", retry_period=p) for p in (0, 64)]
        plan = manifest.make_plan(pop, traces, configs, build)
        manifest.publish_json(self.plan_path, plan)
        return plan

    def prepare(self, stage=None, size=2, disk=64, resume=None):
        return condor.prepare(self.plan_path, self.assets, stage or self.stage, size, 128, disk, 30, resume)

    def collect(self, stage=None, offline=True):
        with contextlib.redirect_stdout(io.StringIO()):
            return condor.collect(self.plan_path, self.assets, stage or self.stage, self.results, offline)

    def test_staging_rejects_wrong_binary_trace_and_insufficient_disk(self):
        plan = self.matrix()
        for spec in ("build", "trace"):
            path = self.assets / plan["runs"][0][spec]["sha256"]
            raw = path.read_bytes()
            path.chmod(0o600)
            path.write_bytes(b"X" * len(raw))
            with self.assertRaisesRegex(ValueError, "asset"):
                self.prepare(self.root / spec)
            path.write_bytes(raw)
        with self.assertRaisesRegex(ValueError, "scratch floor"):
            self.prepare(disk=1)
        self.assertFalse((self.stage / "ready.json").exists())

    def test_stages_reject_reuse_and_detect_changed_packets(self):
        self.matrix(both=True)
        status = self.prepare()
        self.assertEqual((status["groups"], status["runs"]), (2, 4))
        self.assertEqual(len(list((self.stage / "assets").iterdir())), 3)
        with self.assertRaises(FileExistsError):
            self.prepare()
        with next((self.stage / "packets").glob("*.json")).open("ab") as stream:
            stream.write(b" ")
        with self.assertRaisesRegex(ValueError, "stage contents"):
            condor.read_stage(self.stage)

    @unittest.skipUnless(htcondor, "use official HTCondor bindings with CONDOR_CONFIG=/dev/null")
    def test_expanded_replay_collection_and_quarantine(self):
        plan = self.matrix(both=True)
        self.prepare()
        ads = condor.expanded(self.stage)
        self.assertEqual(len(ads), 2)
        self.assertNotEqual(ads[0]["TransferInput"], ads[1]["TransferInput"])
        self.assertTrue(condor.replay(self.stage))
        bundle = next(self.stage.glob("returned-*"))
        summary = bundle / "group.json"
        valid_summary = summary.read_bytes()
        summary.write_text("{}")
        self.assertFalse(self.collect())
        for rid in json.loads(valid_summary)["states"]:
            self.assertFalse((self.results / "runs" / rid / "current.json").exists())
        summary.write_bytes(valid_summary)
        self.assertFalse(self.collect(offline=False))  # a local replay cannot pass as a pool job
        proc = bundle.name.split("-")[-1]
        witness = self.stage / "logs" / f"1.{proc}.replay.json"
        witness_bytes = witness.read_bytes()
        altered = json.loads(witness_bytes)
        altered["exit_code"] = 17
        witness.write_text(json.dumps(altered))
        self.assertFalse(self.collect())
        witness.write_bytes(witness_bytes)
        self.assertTrue(self.collect())
        self.assertTrue(self.collect())  # identical retries are idempotent
        missing = self.root / "withheld"
        bundle.rename(missing)
        self.assertFalse(self.collect())  # preexisting valid state cannot hide missing transfer
        missing.rename(bundle)
        with self.assertRaisesRegex(ValueError, "no pending"):
            self.prepare(self.root / "retry", resume=self.results)
        other = self.root / "other"
        self.prepare(other)
        for p in self.stage.glob("returned-*"):
            shutil.copytree(p, other / p.name)
        self.assertFalse(self.collect(other))  # stale returns from another submission
        run = plan["runs"][0]
        self.assertEqual(runner.inspect_run(run, self.results, self.assets)[0], "valid")
        self.assertFalse(any(p.name == "trace.gz" for p in self.results.rglob("*")))

    def test_live_history_validation_with_constructed_records(self):
        # These are access-point history fixtures, never evidence of a pool job.
        self.matrix()
        self.prepare()
        info, _, rows = condor.read_stage(self.stage)
        packet = rows[0][1]
        path = self.stage / "logs" / "42.history.json"
        ad = {"ClusterId": 42, "ProcId": 0, "BfetchSubmissionId": info["submission_id"],
              "BfetchPacket": packet, "ExitBySignal": False, "JobStatus": 4, "ExitCode": 0}

        def status(data):
            path.write_text(json.dumps(data))
            return condor.terminal_exit(self.stage, info["submission_id"], packet,
                                        self.stage / "returned-g000000-42-0", 42, 0, False, {})

        self.assertEqual(status([ad]), (0, manifest.sha256_file(path)))
        for records in ([], [ad, ad], [dict(ad, JobStatus=5)], [dict(ad, ExitBySignal=True)],
                        [dict(ad, BfetchPacket="wrong")], [dict(ad, ClusterId=41)],
                        [dict(ad, BfetchSubmissionId="other")], [dict(ad, ExitCode=True)]):
            with self.assertRaises(ValueError):
                status(records)

    @unittest.skipUnless(htcondor, "use official HTCondor bindings with CONDOR_CONFIG=/dev/null")
    def test_partial_failure_resume_and_same_hash_recovery(self):
        marker = self.root / "fail-while-present"
        marker.touch()
        plan = self.matrix(marker)
        self.prepare()
        self.assertFalse(condor.replay(self.stage))
        self.assertFalse(self.collect())
        states = runner.coverage(plan, self.results, self.assets)["states"]
        self.assertEqual(sorted(states.values()), ["missing", "valid"])
        marker.unlink()
        retry = self.root / "retry"
        info = self.prepare(retry, resume=self.results)
        self.assertEqual(info["runs"], 1)
        self.assertTrue(condor.replay(retry))
        self.assertTrue(self.collect(retry))
        self.assertTrue(runner.coverage(plan, self.results, self.assets)["complete"])


if __name__ == "__main__":
    unittest.main()
