#!/usr/bin/env python3
"""Check complete independent acquisitions of one frozen plan, including raw streams."""
import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "campaign"))
import manifest
import runner


def verify(plan_file, expected, assets, first, second):
    plan = manifest.load_plan(plan_file)
    manifest.require(plan["campaign_id"] == expected, "wrong registered campaign ID")
    manifest.require(not first.samefile(second), "expected distinct result stores")
    accepted = []
    for store in (first, second):
        rows = {}
        state = runner.coverage(plan, store, assets, evidence=rows)
        manifest.require(state["complete"], f"incomplete acquisition {store}: {state}")
        accepted.append(rows)
    for run in plan["runs"]:
        rid = run["run_id"]
        (a, metrics_a), (b, metrics_b) = (rows[rid] for rows in accepted)
        manifest.require(a["attempt_id"] != b["attempt_id"], f"duplicate attempt for {rid}")
        # An import gets a new attempt ID. Identify the original worker attempt as well.
        originals = []
        for receipt, store in zip((a, b), (first, second)):
            if receipt["import"] is not None:
                path = store / "runs" / rid / "attempts" / receipt["attempt_id"] / "imported-receipt.json"
                receipt = manifest.read_json(path)
            originals.append(receipt["attempt_id"])
        manifest.require(originals[0] != originals[1], f"same original acquisition for {rid}")
        manifest.require(a["stdout_sha256"] == b["stdout_sha256"] and a["stderr_sha256"] == b["stderr_sha256"]
                         and metrics_a == metrics_b, f"independent streams differ for {rid}")
        print(rid, metrics_a["instructions"], metrics_a["cycles"], a["stdout_sha256"], a["stderr_sha256"])
    print(f'{len(plan["runs"])} independent pairs; matched reports and stderr')


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("plan", "assets", "first", "second"):
        p.add_argument("--" + arg, type=Path, required=True)
    p.add_argument("--expect-id", required=True)
    args = p.parse_args()
    verify(args.plan, args.expect_id, args.assets, args.first, args.second)
