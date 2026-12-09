"""Cross-component checks derived from independent review of the worker acceptance path."""
import contextlib
import copy
import io
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import analysis
import condor
import manifest
import runner


class IntegrationReview(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.assets = self.root / "assets"
        self.traces = manifest.collect_traces(manifest.REPO / "cbp2025/sample_traces", "sample-int", self.assets)
        self.configs = [dict(prefetch="bfetch", predictor="oracle", retry_period=n) for n in [0, 64]]

    def test_one_issue_cannot_cause_two_full_window_probe_transfers(self):
        # Simulate a producer double-counting one probe at the LLC. The raw
        # output and receipt are freshly generated, and all-stream byte totals agree.
        source = (HERE / "fixtures/simulator.py").read_text()
        altered = source.replace('    return {\n        "schema":', '''
    if issued:
        m["retry_memory_requests"] += 1
        m["memory_requests"] += 1
        m["llc_read_fills"] += 1
        m["memory_read_bytes"] += e["llc"]["block_bytes"]
    return {
        "schema":''')
        self.assertNotEqual(altered, source)
        double_counter = self.root / "worker"
        double_counter.write_text(altered)
        plan = manifest.make_plan("sample-int", self.traces, self.configs, manifest.demo_build(self.assets, double_counter))
        plan_path = self.root / "plan.json"
        manifest.publish_json(plan_path, plan)
        results = self.root / "results"
        outcomes = {}
        for run in plan["runs"]:
            outcomes[run["effective"]["retry_period"]] = runner.run_one(run, self.assets, results, 30)[0]
        self.assertEqual(outcomes, {0: "valid", 64: "invalid"})
        self.assertFalse(runner.coverage(plan, results, self.assets)["complete"])
        derived = self.root / "derived"
        with self.assertRaises(ValueError):
            analysis.derive(plan_path, results, self.assets, derived)
        self.assertFalse(derived.exists())

    def test_standalone_worker_revalidates_population(self):
        # The transfer worker sees a packet rather than the complete matrix.
        # Give it internally hashed but out-of-population transport metadata.
        plan = manifest.make_plan("sample-int", self.traces, self.configs, manifest.demo_build(self.assets))
        run = copy.deepcopy(plan["runs"][0])
        run["trace"]["name"] = "unlisted/other.gz"
        run["run_id"] = manifest.digest({k: v for k, v in run.items() if k != "run_id"})
        packet = {"schema": "bfetch-group-v1", "campaign_id": plan["campaign_id"], "submission_id": "2" * 32,
                  "group": "g000000", "runs": [run]}
        original = Path.cwd()
        with contextlib.ExitStack() as stack:
            os.chdir(self.root)
            stack.callback(os.chdir, original)
            name = manifest.digest(packet) + ".json"
            Path(name).write_bytes(manifest.canonical(packet))
            returned = Path("returned-g000000-1-0")
            returned.mkdir()
            stack.enter_context(patch.object(runner, "run_one", side_effect=AssertionError("unexpected dispatch")))
            stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
            with self.assertRaises(ValueError):
                condor.worker(name, returned, 30)
            self.assertEqual(list(returned.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
