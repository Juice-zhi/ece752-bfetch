"""Policy identities, local-only enrollment and scoped external review."""
import copy
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import manifest as m
import protocol
import review


class IntegratedScope(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.store = Path(temp.name)
        self.build = m.demo_build(self.store)
        # Controlled bytes only. No native process and no training input required.
        sha = self.build["sha256"]
        self.build.update(core_family="tage-sc-l", linkage="static-elf", target="linux-x86_64", clean=True,
                          dependencies={k: sha for k in ("compile_log_sha256", "link_log_sha256",
                                                         "package_inventory_sha256")})
        self.traces = m.collect_traces(m.REPO / "cbp2025/sample_traces", "sample-int", self.store)
        self.arm = {"prefetch": "bfetch", "predictor": "oracle", "retry_period": 64}

    def test_scope_requires_review_for_exact_run(self):
        reviews = []
        for i, name in enumerate(["simulator", "report", "core:tage-sc-l", "oracle"]):
            p = self.store / f"review-{i}"
            m.publish_json(p, {"schema": "bfetch-gate-review-v1", "gate": name, "reviewer": "fixture",
                               "candidate_sha256": m.digest(self.build), "verdict": "pass",
                               "evidence_sha256": [self.build["sha256"]]})
            reviews.append(p)
        build = review.bind(self.build, reviews, self.store)
        with self.assertRaisesRegex(ValueError, "missing component review"):
            review.bind(self.build, reviews[:-1], self.store)
        with self.assertRaisesRegex(ValueError, "different candidate"):
            review.bind(dict(self.build, recipe=["different"]), reviews, self.store)
        draft = m.make_plan("sample-int", self.traces, [self.arm], build, "architecture", executable=False)
        with self.assertRaisesRegex(ValueError, "unreviewed build"):
            m.validate_plan(draft)
        registered = review.scope(draft, self.store, draft["campaign_id"])
        with patch.dict(m.APPROVED_BUILDS, registered):
            m.validate_plan(draft)
            m.validate_run(draft["runs"][0])
            for fault in [{"memory_disambiguation": "conservative"}, {"warmup": "half"},
                          {"core_history_policy": "cbp-fetch"}, {"bfetch_training_policy": "resolved-prefix"},
                          {"retry_period": 0}]:
                changed = m.make_plan("sample-int", self.traces, [{**self.arm, **fault}], build,
                                      "architecture", executable=False)
                with self.subTest(fault=fault):
                    self.assertNotEqual(changed["campaign_id"], draft["campaign_id"])
                    with self.assertRaisesRegex(ValueError, "unreviewed"):
                        m.validate_plan(changed)
                    with self.assertRaisesRegex(ValueError, "unreviewed"):
                        m.validate_run(changed["runs"][0])
        with self.assertRaisesRegex(ValueError, "registered architecture"):
            review.scope(draft, self.store, "0" * 64)

    def test_local_binding_and_standalone_worker_scope(self):
        native = m.make_plan("sample-int", self.traces, [self.arm], self.build, "validation")
        direct = native["runs"][0]
        m.validate_run(direct)
        bad = copy.deepcopy(direct["trace"])
        bad["name"] = "int/int_0_trace.gz"
        with self.assertRaisesRegex(ValueError, "bundled sample"):
            m.validate_run(m._run(self.build, bad, self.arm, "validation"))
        with self.assertRaisesRegex(ValueError, "limited to bundled"):
            m.make_plan("pilot2", self.traces, [self.arm], self.build, "validation")
        with self.assertRaisesRegex(ValueError, "missing source/build"):
            m.validate_run(m._run(self.build, direct["trace"], self.arm, "architecture"))
        with self.assertRaisesRegex(ValueError, "no validated RUNLTS"):
            m.validate_build(dict(self.build, core_family="runlts"), "validation", True)

    def test_primary_and_model_constraints(self):
        self.assertEqual(set(m.inventory("pilot2")), {"int/int_0_trace.gz", "fp/fp_0_trace.gz"})
        rows = protocol.configurations("primary", ["oracle", "tournament", "tage-sc-l"])
        self.assertEqual(len(rows), 8)
        build = dict(self.build, capabilities=["oracle", "tage-sc-l", "tournament"])
        for row in rows:
            e = m.effective_config(row, self.traces[0], build)
            self.assertEqual((e["memory_disambiguation"], e["core_history_policy"], e["bfetch_training_policy"]),
                             ("ideal_disjoint", "resolved-prefix", "retirement"))
            if e["predictor"] == "tage-sc-l":
                with self.assertRaisesRegex(ValueError, "fetch history"):
                    m.effective_config(dict(row, core_history_policy="cbp-fetch"), self.traces[0], build)
        for fault in ({"seed": 1}, {"core_history_policy": 0}, {"bfetch_training_policy": "speculative"},
                      {"memory_disambiguation": False}):
            with self.subTest(fault=fault), self.assertRaises(ValueError):
                m.effective_config(dict(self.arm, **fault), self.traces[0], build)
