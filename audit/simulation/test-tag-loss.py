"""Verify whether the stock full-report regression detects a dropped provenance bit."""
import argparse
import gzip
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SHA = "2e66acc75fe64261ed25cd164c0432658b31a84f"


def checked(argv, **kwargs):
    return subprocess.run(argv, check=True, **kwargs)


def synthetic_control(work, tree, output):
    trace = work / "phase-control.gz"
    checked([sys.executable, HERE / "make-trace.py", trace])
    argv = ["-b", "-N", "-B", "tournament", "-L", "1", "-F", "1,1,1,1,0", "-w", "16",
            "-D", "9,1,64,1,12,2,64,3,14,4,64,8,40", "-K", "probe=64", trace.name]
    result = checked([tree / "cbp2025/cbp", *argv], cwd=work, capture_output=True, text=True)
    assert "Retry issued :2\n" in result.stdout and "Retry useful :0\n" in result.stdout
    assert "Retry unused evictions :0\n" in result.stdout
    row = dict(argv=argv, returncode=result.returncode, stdout=result.stdout, stderr=result.stderr,
               binary_sha256=hashlib.sha256((tree / "cbp2025/cbp").read_bytes()).hexdigest())
    with (output / "tag-loss-control.json.gz").open("wb") as raw:
        raw.write(gzip.compress(json.dumps(row).encode(), mtime=0))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path, help="new scratch directory")
    parser.add_argument("output", type=Path, help="evidence directory")
    args = parser.parse_args()
    work = args.work.resolve()
    work.mkdir()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    checked(["git", "clone", "--local", "--quiet", ROOT, work / "source"])
    tree = work / "source"
    checked(["git", "switch", "--quiet", "--detach", SHA], cwd=tree)
    driver = tree / "cbp2025/lib/uarchsim.cc"
    source = driver.read_text()
    before = "L1.access(cycle_pf_exec, true, p.address, true, p.pc, p.probe);"
    after = "L1.access(cycle_pf_exec, true, p.address, true, p.pc, false);"
    assert source.count(before) == 1
    driver.write_text(source.replace(before, after))
    with (work / "build.log").open("wb") as log:
        checked(["make", "-C", "cbp2025", "-j2", "cbp"], cwd=tree, stdout=log, stderr=subprocess.STDOUT)
    synthetic_control(work, tree, output)
    reference = tree / "results/retry_sample/native-reference.jsonl.gz"
    data = output / "tag-loss-runs.jsonl.gz"
    program = [sys.executable, "scripts/check_retry_traces.py"]
    unit = checked([sys.executable, "tests/check_retry.py"], cwd=tree, capture_output=True, text=True)
    collect = checked([*program, "collect", "tage", "cbp2025/cbp", data, "--repeats", "2", "--jobs", "2",
                       "--build", SHA + " with uarchsim.cc issue handoff changed from p.probe to false"],
                      cwd=tree, capture_output=True, text=True)
    compare = checked([*program, "compare", reference, data], cwd=tree, capture_output=True, text=True)
    with gzip.open(data, "rt") as f:
        meta = json.loads(next(f))
        rows = [json.loads(line) for line in f]
    # Ground truth of the deliberately introduced defect in the downstream join.
    for row in rows:
        assert re.search(r"^Retry useful :0$", row["stdout"], re.M)
        assert re.search(r"^Retry L1 redundant :0$", row["stdout"], re.M)
        assert re.search(r"^Retry memory requests :0$", row["stdout"], re.M)
    observed = next(r for r in rows if r["case"] == ["int", "oracle", 64, 0])
    metrics = ["Retry issued", "Retry useful", "Retry L1 redundant", "Retry memory requests"]
    def sample_fields(s):
        return {k: int(re.search(r"^" + k + r" :(\d+)$", s, re.M)[1]) for k in metrics}
    with gzip.open(tree / "results/retry_sample/native-revised.jsonl.gz", "rt") as f:
        next(f)
        unchanged = next(r for r in map(json.loads, f) if r["case"] == observed["case"])
    results = dict(unit_stdout=unit.stdout, collect_stdout=collect.stdout, compare_stdout=compare.stdout,
                   mutation={"original": before, "replacement": after, "commit": SHA},
                   mutant_sha256=meta["binary_sha256"],
                   historical_reference_file_sha256=hashlib.sha256(reference.read_bytes()).hexdigest(),
                   case=observed["case"], fresh_mutant=sample_fields(observed["stdout"]),
                   historical_unmodified=sample_fields(unchanged["stdout"]))
    assert results["fresh_mutant"]["Retry issued"] > 0
    print(json.dumps(results, indent=2))
    (output / "tag-loss.json").write_text(json.dumps(results, indent=2) + "\n")


if __name__ == "__main__":
    main()
