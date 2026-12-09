import copy
import itertools
import json
from pathlib import Path
import random
import sys
import subprocess
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import cohort
import manifest as m


def seal_run(run):
    body = {k: v for k, v in run.items() if k != "run_id"}
    run["run_id"] = m.digest(body)


class ManifestTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.assets = Path(cls.tmp.name) / "assets"
        cls.build = m.demo_build(cls.assets)
        cls.traces = m.collect_traces(m.REPO / "cbp2025/sample_traces", "samples", cls.assets)
        cls.configs = [{"prefetch": "bfetch", "predictor": "oracle", "retry_period": p} for p in (0, 64)]
        cls.plan = m.make_plan("samples", cls.traces, cls.configs, cls.build)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_order_independence_and_run_membership(self):
        for traces, configs in itertools.product(itertools.permutations(self.traces),
                                                   itertools.permutations(self.configs)):
            trial = m.make_plan("samples", list(traces), list(configs), self.build)
            self.assertEqual(m.canonical(self.plan), m.canonical(trial))
        one = m.make_plan("sample-int", [r for r in self.traces if r["name"].startswith("int/")],
                          self.configs, self.build)
        self.assertTrue({r["run_id"] for r in one["runs"]} < {r["run_id"] for r in self.plan["runs"]})

    def test_inconsistent_config(self):
        invalid = [{"retry_period": -1}, {"retry_period": 64.0}, {"retry_period": True},
                   {"retry_period": "64"}, {"retry_period": 2**64}, {"retry_phase": 64},
                   {"retry_phase": -1}, {"retry_period": 0, "retry_phase": 1}, {"width": 4},
                   {"ldst_lanes": 0}, {"warmup": 0}, {"warmup": "yes"},
                   {"warmup": self.traces[0]["instructions"]}, {"predictor": "runlts"},
                   {"core_branch_predictor": "runlts"}, {"prefetch": "stride"}, {"mht_entries": 79},
                   {"l1": {"bytes": 2}}, {"l1": dict(m.CACHE["l1"], block_bytes=0)},
                   {"l1": dict(m.CACHE["l1"], bytes=1)}, {"seed": None}, {"": "x"}]
        for diff in invalid:
            cfg = {**self.configs[1], **diff}
            with self.subTest(diff=diff), self.assertRaises(ValueError):
                m.effective_config(cfg, self.traces[0], self.build)
        m.effective_config({**self.configs[1], "retry_period": 2**64-1}, self.traces[0], self.build)

    def test_no_duplicate_semantic_cells_or_inputs(self):
        for configs in ([], self.configs * 2, [self.configs[0], {**self.configs[0], "retry_phase": 0}]):
            with self.assertRaises(ValueError):
                m.make_plan("samples", self.traces, configs, self.build)
        for traces in ([], self.traces[:1], self.traces[:1] * 2):
            with self.assertRaises(ValueError):
                m.make_plan("samples", traces, self.configs, self.build)

    def test_rehashed_subset_wrong_order_or_corrupt_pair_rejected(self):
        for fault in ("drop", "duplicate", "swap", "cfg", "argv", "version", "bool"):
            plan = copy.deepcopy(self.plan)
            run = plan["runs"][0]
            if fault == "drop":
                plan["runs"].pop()
            elif fault == "duplicate":
                plan["runs"][-1] = run
            elif fault == "swap":
                plan["runs"].reverse()
            elif fault == "cfg":
                run["requested"]["retry_period"] = 7
                seal_run(run)
            elif fault == "argv":
                run["argv"] = ["./simulator"]
                seal_run(run)
            elif fault == "version":
                run["report_schema"] = "future"
                seal_run(run)
            else:
                run["effective"]["shadow_mode"] = False
                seal_run(run)
            # Serialize/deserialise to model an on-disk attacker, including newly hashed envelope.
            plan["campaign_id"] = m.digest({k: v for k, v in plan.items() if k != "campaign_id"})
            with self.subTest(fault=fault), self.assertRaises(ValueError):
                m.validate_plan(json.loads(m.canonical(plan)))

    def test_strict_parser_duplicate_unknown_and_numeric_values(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "plan"
            for payload in (b'{"x":1,"x":1}', b'{"f":NaN}', b'{"f":2.00}', b'{}extra', b'\xff'):
                p.write_bytes(payload)
                with self.subTest(payload=payload), self.assertRaises(ValueError):
                    m.read_json(p)
            p.unlink()
            m.publish_json(p, self.plan)
            self.assertEqual(m.load_plan(p), self.plan)
            with self.assertRaises(FileExistsError):
                m.publish_json(p, {})

    def test_independently_pinned_campaign(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "plan.json"
            m.publish_json(path, self.plan)
            command = [sys.executable, str(m.HERE / "manifest.py"), "check", "--draft", str(path), "--expect-id"]
            subprocess.run(command + [self.plan["campaign_id"]], check=True, capture_output=True)
            denied = subprocess.run(command + ["0" * 64], capture_output=True)
            self.assertNotEqual(0, denied.returncode)
            self.assertIn(b"registered campaign ID mismatch", denied.stderr)

    def test_frozen_sample_and_gates(self):
        for key, value in (("name", "other/swapped.gz"), ("bytes", 1), ("sha256", "0" * 64),
                           ("instructions", 1)):
            run = copy.deepcopy(self.plan["runs"][0])
            run["trace"][key] = value
            seal_run(run)
            with self.subTest(key=key), self.assertRaises(ValueError):
                m.validate_run(run)
        # Spoofed approvals and a resealed architectural plan cannot open the shipped registry.
        forged = dict(self.build, clean=True, linkage="static-elf", core_family="tage-sc-l",
                      gate_evidence={x: "0" * 64 for x in ("oracle", "simulator", "report", "core:tage-sc-l")})
        plan = m.make_plan("samples", self.traces, self.configs, forged, "architecture", executable=False)
        m.validate_plan(plan, executable=False)
        with self.assertRaisesRegex(ValueError, "unreviewed build"):
            m.validate_plan(plan)
        with self.assertRaisesRegex(ValueError, "unreviewed build"):
            m.validate_run(plan["runs"][0])

    def test_compiled_core_gate_even_when_perfect(self):
        build = dict(self.build, clean=True, linkage="static-elf", core_family="runlts",
                     capabilities=["oracle"], gate_evidence={k: "1" * 64 for k in ("oracle", "simulator", "report")})
        plan = m.make_plan("samples", self.traces, self.configs, build, "architecture", executable=False)
        e = plan["runs"][0]["effective"]
        self.assertEqual(("perfect", "runlts"), (e["core_branch_predictor"], e["compiled_core_family"]))
        with self.assertRaisesRegex(ValueError, "missing source/build/predictor gate"):
            m.validate_plan(plan)
        with self.assertRaisesRegex(ValueError, "inconsistent linked predictor"):
            m.validate_build(dict(build, capabilities=["oracle", "tage-sc-l"]), "architecture", executable=False)
        with self.assertRaisesRegex(ValueError, "unsupported core predictor"):
            m.effective_config(dict(self.configs[0], core_branch_predictor="tage-sc-l"), self.traces[0], build)
        real_core = m.effective_config(dict(self.configs[0], core_branch_predictor="runlts"), self.traces[0], build)
        self.assertEqual("runlts", real_core["core_branch_predictor"])

    def test_run_identity_commits_to_all_typed_inputs(self):
        run = self.plan["runs"][0]
        effective = run["effective"]
        rng = random.Random(10043)
        for _ in range(256):
            r = copy.deepcopy(run)
            key = rng.choice(sorted(effective))
            r["effective"][key] = rng.choice([False, -1, "shadow", None, 100])
            if m.canonical(r) == m.canonical(run):
                continue
            seal_run(r)
            self.assertNotEqual(r["run_id"], run["run_id"])
            with self.assertRaises(ValueError):
                m.validate_run(r)

    def test_training_roster_and_inventory_without_corpus(self):
        # Synthetic digests exercise contracts only. They never enter executable plans.
        refs = cohort.official_inventory()
        rows = [{"name": name, "bytes": ref["bytes"], "instructions": ref["instructions"],
                 "sha256": m.digest(name)} for name, ref in refs.items()]
        fixture = {"schema": "bfetch-campus-inventory-v1", "traces": rows}
        build = dict(self.build, clean=True, linkage="static-elf", core_family="tage-sc-l")
        for name, n in (("training105", 105), ("selected16", 16), ("complement89", 89)):
            subset = [r for r in rows if r["name"] in m.inventory(name)]
            m.check_inventory(fixture, name, subset)
            plan = m.make_plan(name, subset, self.configs, build, "architecture", executable=False)
            self.assertEqual(n * 2, len(plan["runs"]))
        changed = copy.deepcopy(rows)
        changed[0]["sha256"], changed[1]["sha256"] = changed[1]["sha256"], changed[0]["sha256"]
        with self.assertRaisesRegex(ValueError, "differ from frozen"):
            m.check_inventory(fixture, "training105", changed)
