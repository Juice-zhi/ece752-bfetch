import copy
import gzip
import hashlib
import json
from pathlib import Path
import random
import shutil
import subprocess
import sys
import tempfile
import unittest

CAMPAIGN = Path(__file__).resolve().parents[1]
ROOT = CAMPAIGN.parents[1]
sys.path.insert(0, str(CAMPAIGN))
from report import parse_report


def wire(obj):
    return (json.dumps(obj, separators=(",", ":")) + "\n").encode()


class ReportValidation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Exercise the producer as a separate process with only transferred files.
        trace = ROOT / "cbp2025/sample_traces/int/sample_int_trace.gz"
        source = CAMPAIGN / "fixtures/simulator.py"
        cls.run_spec = {
            "run_id": "2" * 64, "purpose": "transport", "report_schema": "bfetch-report-v2",
            "argv": ["./simulator", "--campaign-input", "run.json", "trace.gz"],
            "effective": {"prefetch": "bfetch", "predictor": "oracle", "retry_period": 64,
                          "retry_phase": 0, "llc": {"block_bytes": 128}, "fetch_width": 16,
                          "core_branch_predictor": "perfect", "memory_cycles_per_block": 0, "warmup_instructions": 0,
                          "measurement_instructions": 997301},
            "build": {"sha256": hashlib.sha256(source.read_bytes()).hexdigest()},
            "trace": {"name": "int/sample_int_trace.gz", "bytes": trace.stat().st_size,
                      "sha256": hashlib.sha256(trace.read_bytes()).hexdigest(), "instructions": 997301},
        }
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            shutil.copy(source, folder / "simulator")
            (folder / "trace.gz").write_bytes(trace.read_bytes())
            (folder / "run.json").write_bytes(wire(cls.run_spec))
            result = subprocess.run(cls.run_spec["argv"], cwd=folder, capture_output=True, check=True)
        cls.output = result.stdout
        cls.report = json.loads(cls.output)

    def reject(self, data):
        with self.assertRaises(ValueError):
            parse_report(data, self.run_spec)

    def test_known_transport(self):
        m = parse_report(self.output, self.run_spec)
        self.assertEqual((m["instructions"], m["retry_issued"], m["retry_useful"]), (997301, 1, 1))

    def test_real_archived_report_is_historical(self):
        with gzip.open(ROOT / "audit/method/pilot-raw/sample-ad-plus-probe64.stdout.gz", "rb") as f:
            old = f.read()
        self.reject(old)
        self.reject(old + self.output)

    def test_framing_and_encoding(self):
        # Includes concatenated enabled and period-zero headers (audit/method/check_gates.py).
        other = self.output.replace(b'"retry_period":64', b'"retry_period":0')
        for bad in [b"", self.output + b"\n", b" " + self.output, self.output + other, self.output[:-1], self.output[:-3],
                    b"NOTE\n" + self.output, self.output + b"EOF\n", b"\xff\n", b"{}\x00\n",
                    b"[]\n", b"null\n", b"[" * 1500 + b"]" * 1500 + b"\n",
                    self.output.replace(b'"retry_issued":1', b'"retry_issued":0,"retry_issued":1'),
                    self.output.replace(b'"instructions":997301', b'"instructions":NaN')]:
            with self.subTest(prefix=bad[:48]):
                self.reject(bad)

    def test_every_required_field_individually_removed(self):
        fields = [()] + [(k,) for k in ("window", "metrics", "effective", "termination", "trace")]
        for path in fields:
            current = self.report[path[0]] if path else self.report
            for k in current:
                bad = copy.deepcopy(self.report)
                target = bad[path[0]] if path else bad
                del target[k]
                with self.subTest(path=path, key=k):
                    self.reject(wire(bad))

    def test_faults_preserving_instruction_count(self):
        # Trace swap, wrong denominator settings, wrong argv/build/config and absent EOF
        # each defeated a historical driver/reader, even with well-formed scalar output.
        mutations = [
            ("trace", "name", "infra/infra_5_trace.gz"), ("trace", "sha256", "a" * 64),
            ("effective", "retry_period", 0), ("effective", "retry_phase", 1),
            ("effective", "predictor", "tournament"), ("effective", "fetch_width", 1),
            ("effective", "perfect_cache", True), ("effective", "core_branch_predictor", "tage-sc-l"),
            ("effective", "pipeline_fill_latency", 50), ("effective", "retry_phase", False),
            ("termination", "reason", "instruction-limit"), ("termination", "decoded_records", 997300),
            ("termination", "retired_instructions", 997300), ("window", "kind", "last-half"),
            ("window", "start_instruction", 7), ("window", "end_instruction", 957301),
            ("window", "end_cycle", 996301), ("metrics", "instructions", 0),
            ("metrics", "cycles", 2**64), ("metrics", "cycles", 997301.0),
        ]
        for parent, key, value in mutations:
            bad = copy.deepcopy(self.report)
            bad[parent][key] = value
            with self.subTest(parent=parent, key=key, value=value):
                self.reject(wire(bad))
        for key, val in (("binary_sha256", "0"*64), ("schema", "bfetch-report-unknown"),
                         ("run_id", "0"*64), ("purpose", "architecture"), ("argv", ["bad"])):
            self.reject(wire({**self.report, key: val}))

    def test_conservation_and_strong_typing(self):
        mutations = dict(retry_queue_pending=1, retry_unresolved=1, retry_redundant=1,
                         retry_issued=True, retry_phase_at_end=1, retry_eligible=2, retry_queued=0,
                         retry_recovered_later_allowed_pcs=1, l1_prefetch_misses=2, memory_read_bytes=1,
                         cond_mispredictions=1, retry_ldst_putbacks=1, retry_memory_wait_cycles=1, memory_wait_cycles=1,
                         retry_memory_requests=2, memory_requests=2, retry_opportunities=-1)
        for k, v in mutations.items():
            bad = copy.deepcopy(self.report)
            bad["metrics"][k] = v
            with self.subTest(field=k, value=v):
                self.reject(wire(bad))

    def test_independent_census_and_use_tags(self):
        for k in ("retry_unlooked_up", "retry_untouched_pending", "retry_untouched_resident", "retry_feedback_pending"):
            for suffix in ("", "_at_start"):
                bad = copy.deepcopy(self.report)
                bad["metrics"][k + suffix] = 1
                with self.subTest(field=k + suffix):
                    self.reject(wire(bad))
        for k in ("data_timely", "data_late", "first_load_touch", "first_store_touch", "first_forwarded_touch"):
            bad = copy.deepcopy(self.report)
            bad["metrics"]["retry_" + k] = bad["metrics"]["prefetch_" + k] + 1
            with self.subTest(field=k):
                self.reject(wire(bad))

    def test_first_touch_delivery_and_data_provenance(self):
        for fault in ("lost_feedback", "duplicate_data", "duplicate_touch"):
            bad = copy.deepcopy(self.report)
            m = bad["metrics"]
            if fault == "lost_feedback":
                m.update(retry_useful=0, retry_unused=1)
            elif fault == "duplicate_data":
                m["prefetch_data_late"] = 1
            else:
                m["prefetch_first_store_touch"] = 1
            with self.subTest(fault=fault):
                self.reject(wire(bad))
        # A tag touch can precede its delivery, including at the final retirement cycle.
        outstanding = copy.deepcopy(self.report)
        outstanding["metrics"].update(retry_useful=0, retry_unresolved=1, retry_feedback_pending=1)
        self.assertEqual(parse_report(wire(outstanding), self.run_spec)["retry_feedback_pending"], 1)

    def test_zero_period_rejects_positive_report(self):
        run = copy.deepcopy(self.run_spec)
        bad = copy.deepcopy(self.report)
        run["effective"]["retry_period"] = bad["effective"]["retry_period"] = 0
        with self.assertRaises(ValueError):
            parse_report(wire(bad), run)

    def test_partial_and_unknown_objects(self):
        rng = random.Random(341)
        for _ in range(100):
            self.reject(self.output[:rng.randrange(len(self.output) - 2)] + b"\n")
        self.reject(wire({**self.report, "extra_window": self.report["window"]}))

    def test_warm_boundary_balances(self):
        run = copy.deepcopy(self.run_spec)
        obs = copy.deepcopy(self.report)
        e = run["effective"]
        e.update(warmup_instructions=100, measurement_instructions=997201)
        obs["effective"] = e
        obs["window"].update(start_instruction=100, start_cycle=80)
        m = obs["metrics"]
        m.update(instructions=997201, cycles=997221, retry_queue_at_start=1, retry_expired=1,
                 retry_unresolved_at_start=2, retry_untouched_resident_at_start=2, retry_unused=2)
        self.assertEqual(parse_report(wire(obs), run)["retry_unresolved_at_start"], 2)
        m["retry_queue_at_start"] = 0
        with self.assertRaises(ValueError):
            parse_report(wire(obs), run)


if __name__ == "__main__":
    unittest.main()
