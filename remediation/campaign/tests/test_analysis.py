import csv
import hashlib
import io
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import analysis
import cohort
import manifest
import protocol
from report import METRICS


def synthetic_plan():
    # No trace bytes or simulator outcomes. Exercise the analysis over the full
    # named finite population with deliberately unequal cycle weights.
    roster = cohort.official_inventory()
    traces = [{"name": n, "instructions": r["instructions"], "bytes": r["bytes"],
               "sha256": hashlib.sha256(n.encode()).hexdigest()} for n, r in roster.items()]
    build = {"source_revision": "0" * 40, "source_tree": "1" * 40, "sha256": "2" * 64,
             "clean": True, "bytes": 1, "recipe": ["test-fixture"], "toolchain": {"test": "x"},
             "dependencies": {"test": "x"}, "target": "test", "linkage": "static-elf",
             "core_family": "tage-sc-l", "capabilities": ["oracle"], "gate_evidence": {}}
    plan = manifest.make_plan("training105", traces, protocol.configurations("primary", ["oracle"]),
                              build, "architecture", executable=False)
    metrics = {}
    rng = random.Random(42)
    for r in plan["runs"]:
        cycles = rng.randrange(1000, 10000)
        m = dict.fromkeys(METRICS, 0)
        m.update(instructions=r["trace"]["instructions"], cycles=cycles)
        metrics[r["run_id"]] = (dict.fromkeys(("attempt_id", "stdout_sha256", "stderr_sha256"), "test"), m)
    return plan, metrics


class PairedAnalysis(unittest.TestCase):
    def test_fixed_cohorts_and_effects(self):
        plan, accepted = synthetic_plan()
        runs, pairs, settings = analysis.build_tables(plan, accepted)
        rows = analysis.summarize(pairs, "training105", {r["run_id"]: r for r in runs})
        self.assertEqual((len(runs), len(pairs), len(settings)), (420, 525, 1))
        self.assertEqual(set(cohort.SELECTED), {
            f"{p.name.split('_')[0]}/{p.stem}.gz"
            for p in (HERE.parents[1] / "results/noprobe_test").glob("*.log")})
        by_cohort = {r["cohort"]: r for r in rows if r["baseline"] == "p0"}
        self.assertEqual({k: r["n"] for k, r in by_cohort.items()},
                         dict(training105=105, selected16=16, complement89=89))
        effect = by_cohort["training105"]
        exact = [p for p in pairs if p["baseline"] == "p0"]
        self.assertAlmostEqual(effect["pooled_cycles_ratio"],
                               sum(p["baseline_cycles"] for p in exact) / sum(p["treatment_cycles"] for p in exact))
        self.assertNotAlmostEqual(effect["geomean_ratio"], effect["pooled_cycles_ratio"])
        self.assertEqual(effect["regressions_gt_1pct"],
                         sum(p["treatment_cycles"] * .99 > p["baseline_cycles"] for p in exact))
        shuffled = plan.copy()
        shuffled["runs"] = list(reversed(plan["runs"]))
        self.assertEqual(analysis.build_tables(shuffled, accepted), (runs, pairs, settings))

    def test_unequal_pair_and_incomplete_population(self):
        for fault in ("window", "missing_cell", "wrong_build", "wrong_arch", "aliased_trace", "no_control"):
            with self.subTest(fault=fault):
                plan, accepted = synthetic_plan()
                run = plan["runs"][0]
                if fault == "window":
                    run["effective"]["warmup_instructions"] += 1
                elif fault == "missing_cell":
                    plan["runs"].pop()
                elif fault == "wrong_build":
                    run["build"] = dict(run["build"], source_revision="7" * 40)
                elif fault == "wrong_arch":
                    run["effective"]["memory_cycles_per_block"] += 1
                elif fault == "aliased_trace":
                    run["trace"]["sha256"] = next(r["trace"]["sha256"] for r in plan["runs"]
                                                  if r["trace"]["name"] != run["trace"]["name"])
                else:
                    plan["runs"] = [r for r in plan["runs"] if r["effective"]["prefetch"] != "stride"]
                    accepted = {r["run_id"]: accepted[r["run_id"]] for r in plan["runs"]}
                with self.assertRaises(ValueError):
                    analysis.build_tables(plan, accepted)

    def test_preregistered_variants(self):
        roster = cohort.official_inventory()
        self.assertEqual(len(roster), 105)
        self.assertEqual(set(roster), cohort.population_names("selected16") | cohort.population_names("complement89"))
        self.assertFalse(cohort.population_names("selected16") & cohort.population_names("complement89"))
        plan, _ = synthetic_plan()
        for family in ("tage-sc-l", "runlts"):
            caps = sorted(("oracle", "tournament", family))
            build = dict(plan["matrix"]["build"], core_family=family, capabilities=caps)
            for block in protocol.BLOCKS:
                if block != "primary" and family != "tage-sc-l":
                    continue
                rows = protocol.configurations(block, caps if block == "primary" else [family])
                effective = [manifest.effective_config(r, plan["runs"][0]["trace"], build) for r in rows]
                self.assertEqual(len(rows), len({manifest.digest(e) for e in effective}))
                self.assertEqual({e["compiled_core_family"] for e in effective}, {family})

    def test_replay_rederive_reject_tampering(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            assets, results, plan = (root / p for p in ("assets", "results", "plan.json"))
            subprocess.run([sys.executable, str(HERE / "manifest.py"), "demo", "--smoke", "--assets",
                            str(assets), "--out", str(plan)], check=True, capture_output=True)
            subprocess.run([sys.executable, str(HERE / "runner.py"), "run", str(plan), str(results),
                            "--assets", str(assets), "--workers", "2", "--timeout", "90"],
                           check=True, capture_output=True)
            first = analysis.derive(plan, results, assets, root / "a")
            with self.assertRaisesRegex(ValueError, "registered campaign ID"):
                analysis.derive(plan, results, assets, root / "wrong", "0" * 64)
            self.assertFalse((root / "wrong").exists())
            second = analysis.derive(plan, results, assets, root / "b", first["campaign_id"])
            self.assertEqual(first, second)
            for name in [*first["files"], "provenance.json"]:
                self.assertEqual((root / "a" / name).read_bytes(), (root / "b" / name).read_bytes())
            self.assertTrue(any(name.endswith(".svg") for name in first["files"]))
            rows = list(csv.DictReader(io.StringIO((root / "a/runs.csv").read_text())))
            self.assertEqual(len(rows), 2)
            for r in rows:
                raw = results / r["raw_dir"] / "stdout"
                self.assertEqual(r["stdout_sha256"], hashlib.sha256(raw.read_bytes()).hexdigest())
            with self.assertRaises(ValueError):
                analysis.derive(plan, results, assets, results / "accidental-derived")
            with raw.open("ab") as f:
                f.write(b"{}")
            with self.assertRaises(ValueError):
                analysis.derive(plan, results, assets, root / "tampered")
            self.assertFalse((root / "tampered").exists())


if __name__ == "__main__":
    unittest.main()
