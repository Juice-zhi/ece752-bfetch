"""Run and retain same-ELF native validation on both bundled traces, twice."""
import argparse
import gzip
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
CAMPAIGN = ROOT / "remediation/campaign"
sys.path.insert(0, str(CAMPAIGN))
import manifest
import protocol
import report
import runner


def check_archive(archive):
    plan = archive["plan"]
    manifest.validate_plan(plan)
    build = plan["matrix"]["build"]
    for key in ("compile_log_sha256", "link_log_sha256", "package_inventory_sha256"):
        assert hashlib.sha256(archive["build_evidence"][key].encode()).hexdigest() == build["dependencies"][key]
    rows = archive["rows"]
    assert len(rows) == len(plan["runs"]) == 32
    for run, row in zip(plan["runs"], rows):
        raw = row["stdout"].encode()
        metrics = report.parse_report(raw, run)
        assert len({r["attempt_id"] for r in row["receipts"]}) == 2
        for receipt in row["receipts"]:
            assert receipt["state"] == "valid" and receipt["import"] is None
            assert receipt["argv"] == run["argv"] and receipt["build_sha256"] == build["sha256"]
            assert receipt["trace_sha256"] == run["trace"]["sha256"]
            assert receipt["run_id"] == run["run_id"] and receipt["exit_code"] == 0
            assert receipt["stdout_sha256"] == hashlib.sha256(raw).hexdigest()
            assert receipt["stderr_sha256"] == hashlib.sha256(row["stderr"].encode()).hexdigest()
        assert len(row["receipts"]) == 2 and metrics["cycles"] > 0
    for trace in plan["matrix"]["traces"]:
        for model in ("ideal_disjoint", "conservative"):
            cases = [r["effective"] for r in plan["runs"] if
                     r["trace"] == trace and r["effective"]["memory_disambiguation"] == model]
            assert {(r["prefetch"], r["predictor"], r["retry_period"]) for r in cases} == {
                ("none","none",0), ("stride","none",0),
                *(( "bfetch", k, p) for k in ("oracle","tage-sc-l","tournament") for p in (0,64))}


def collect(work, out, workers):
    assets = work / "assets"
    build = manifest.read_json(work / "build.json")
    traces = manifest.collect_traces(ROOT / "cbp2025/sample_traces", "samples", assets)
    families = ["oracle", "tage-sc-l", "tournament"]
    cells = protocol.configurations("primary", families) + protocol.configurations("disambiguation", families)
    plan = manifest.make_plan("samples", traces, cells, build, purpose="validation")
    planfile = work / "bundled.json"
    if planfile.exists():
        assert manifest.load_plan(planfile) == plan
    else:
        manifest.publish_json(planfile, plan)
    stores = [work / "repeat-1", work / "repeat-2"]
    for store in stores:
        subprocess.run([sys.executable, CAMPAIGN/"runner.py", "run", planfile, store,
                        "--assets", assets, "--workers", str(workers), "--timeout", "600"], check=True)
    rows = []
    for run in plan["runs"]:
        row = {"receipts":[]}
        for store in stores:
            receipt, _ = runner.accepted(run, store, assets)
            attempt = store/"runs"/run["run_id"]/"attempts"/receipt["attempt_id"]
            row["receipts"].append(receipt)
            for name in ("stdout","stderr"):
                stream = (attempt/name).read_bytes().decode()
                if name in row and row[name] != stream:
                    raise ValueError(f"repeat differs in {name} for {run['run_id']}")
                row[name] = stream
        rows.append(row)
    archive = {"plan":plan,"rows":rows,"build_evidence":{}}
    for key in ("compile_log_sha256","link_log_sha256","package_inventory_sha256"):
        data = (assets/build["dependencies"][key]).read_bytes()
        assert hashlib.sha256(data).hexdigest() == build["dependencies"][key]
        archive["build_evidence"][key] = data.decode()
    check_archive(archive)
    out.write_bytes(gzip.compress(json.dumps(archive,sort_keys=True).encode(), mtime=0))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--work", type=Path, help="directory containing build.json and assets")
    ap.add_argument("--evidence", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=2)
    args = ap.parse_args()
    if args.work:
        collect(args.work.resolve(), args.evidence, args.workers)
    archive = json.loads(gzip.decompress(args.evidence.read_bytes()))
    check_archive(archive)
    print("Verified 32 same-build configurations, two receipts and byte-identical streams per configuration")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("validation requires Python assertions")
    main()
