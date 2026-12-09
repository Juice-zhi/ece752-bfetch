#!/usr/bin/env python3
"""Exercise the actual staged ELF and bundled bytes. Requires a clean build.py attestation."""
import argparse
import copy
import json
from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "remediation/campaign"))
import manifest
import report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("build", type=Path)
    parser.add_argument("assets", type=Path)
    parser.add_argument("--raw", type=Path, help="save positive and negative diagnostics")
    args = parser.parse_args()
    b = manifest.read_json(args.build)
    manifest.validate_build(b, "validation", True)
    name = "fp/sample_fp_trace.gz"
    total, size, sha = manifest.SAMPLES[name]
    trace = dict(name=name, bytes=size, instructions=total, sha256=sha)
    cfg = dict(prefetch="bfetch", predictor="oracle", retry_period=64, retry_phase=13,
               warmup="half", ldst_lanes=2, alu_lanes=4, fetch_width=8, window_size=256,
               memory_cycles_per_block=8, brtc_entries=512, mht_entries=256, bfetch_width=2,
               core_branch_predictor="tage-sc-l", core_history_policy="cbp-fetch",
               bfetch_training_policy="resolved-prefix", memory_disambiguation="conservative")
    run = manifest._run(b, trace, cfg, "validation")
    manifest.validate_run(run)
    if args.raw:
        args.raw.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp)
        shutil.copyfile(args.assets / b["sha256"], stage / "simulator")
        os.chmod(stage / "simulator", 0o500)
        shutil.copyfile(ROOT / "cbp2025/sample_traces" / name, stage / "trace.gz")

        def invoke(raw, case, argv=manifest.ARGV):
            (stage / "run.json").write_bytes(raw)
            result = subprocess.run(argv, cwd=stage, env={"PATH":os.defpath, "LC_ALL":"C"},
                                    check=False, capture_output=True, timeout=300)
            if args.raw:
                for suffix, data in (("run.json",raw),("out",result.stdout),("err",result.stderr)):
                    (args.raw / f"{case}.{suffix}").write_bytes(data)
            return result

        positive = invoke(manifest.canonical(run), "valid")
        if positive.returncode:
            raise ValueError(positive.stderr.decode())
        metrics = report.parse_report(positive.stdout, run)
        r = json.loads(positive.stdout)
        assert metrics == r["metrics"]
        assert r["window"]["start_instruction"] == total // 2
        assert r["window"]["end_instruction"] == total
        assert r["metrics"]["memory_wait_cycles"] > 0 and r["metrics"]["bfetch_issued"] > 0
        assert r["binary_sha256"] == manifest.sha256_file(stage/"simulator")
        assert r["trace"]["sha256"] == manifest.sha256_file(stage/"trace.gz")
        print(json.dumps({"build":b["source_revision"], "binary":r["binary_sha256"],
                          "run_id":run["run_id"], "window":r["window"],
                          "bfetch_issued":r["metrics"]["bfetch_issued"]}, sort_keys=True))

        def invalid(raw, case, argv=manifest.ARGV):
            p = invoke(raw, case, argv)
            assert p.returncode != 0 and not p.stdout, (case, p.returncode, p.stdout[:100])
            print(f"{case}: rejected, stdout empty")

        raw = manifest.canonical(run)
        invalid(raw, "actual-argv", ["./simulator","--campaign-input","run.json","wrong.gz"])
        invalid(raw.replace(b'"purpose":', b'"purpose":"validation","purpose":', 1), "duplicate")
        invalid(raw + b'{}', "trailing-document")
        invalid(raw.replace(b'"seed":0', b'"seed":0.0', 1), "float")
        invalid(raw.replace(b'"seed":0', b'"seed":false', 1), "boolean")
        for case, path, value in [
                ("seal", ("run_id",), "0"*64),
                ("binary", ("build","sha256"), "0"*64),
                ("trace", ("trace","sha256"), "0"*64),
                ("trace-name", ("trace","name"), "fp/unregistered.gz"),
                ("trace-count", ("trace","instructions"), total-1),
                ("incompatible-policy", ("requested","predictor"), "tage-sc-l"),
                ("unsupported-seed", ("requested","seed"), 1),
                ("range", ("requested","ldst_lanes"), 0),
                ("phase", ("requested","retry_phase"), 64),
                ("unsupported-parameter", ("requested","extra"), 0),
                ("wrong-effective", ("effective","memory_disambiguation"), "ideal_disjoint"),
                ("unreviewed-architecture", ("purpose",), "architecture"),
                ("schema", ("report_schema",), "bfetch-report-v1"),
                ("runlts", ("build","core_family"), "runlts")]:
            changed = copy.deepcopy(run)
            obj = changed
            for key in path[:-1]:
                obj = obj[key]
            obj[path[-1]] = value
            if case != "seal":
                del changed["run_id"]
                changed["run_id"] = manifest.digest(changed)
            invalid(manifest.canonical(changed), case)
        with (stage/"trace.gz").open('ab') as stream:
            stream.write(b'X')
        invalid(raw, "opened-file-mismatch")


if __name__ == "__main__":
    main()
