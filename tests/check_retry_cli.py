"""Check strict decimal interval parsing. Optionally archive the simulator output."""
import argparse
import gzip
import hashlib
import json
import platform
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SIM = Path("cbp2025/cbp")
TRACE = Path("cbp2025/sample_traces/int/sample_int_trace.gz")


def capture(*argv):
    return subprocess.check_output(argv, cwd=ROOT, text=True).strip()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, help="create a new gzip JSONL evidence file")
    args = parser.parse_args()
    records = [{
        "head": capture("git", "rev-parse", "HEAD"),
        "status": capture("git", "status", "--porcelain=v1"),
        "cwd": str(ROOT), "platform": platform.platform(),
        "compiler": capture("g++", "-dumpfullversion"),
        "binary_sha256": hashlib.sha256((ROOT / SIM).read_bytes()).hexdigest(),
        "trace_sha256": hashlib.sha256((ROOT / TRACE).read_bytes()).hexdigest(),
        "seed": "no seed option",
    }]
    invalid = ("probe", "probe=", "probe=-1", "probe=7x", "probe=18446744073709551616")
    maximum = "18446744073709551615"
    for knob in (*invalid, f"probe={maximum}"):
        argv = [str(SIM), "-b", "-N", "-B", "oracle", "-K",
                f"brtc=4096,mht=2048,width=4,{knob}", str(TRACE)]
        run = subprocess.run(argv, cwd=ROOT, capture_output=True, text=True)
        records.append(dict(argv=argv, exit_code=run.returncode,
                            stdout=run.stdout, stderr=run.stderr))
        if knob in invalid:
            if run.returncode == 0 or "Invalid B-Fetch probe interval" not in run.stderr:
                raise SystemExit(f"expected a rejected interval for {knob!r}")
        elif (run.returncode or f"BFETCH_PROBE_PERIOD = {maximum}\n" not in run.stdout
              or "Retry eligible :0\n" not in run.stdout
              or "instructions = 997301\n" not in run.stdout):
            raise SystemExit("large unsigned interval failed the integer-trace check")
        print(f"PASS {knob} (exit {run.returncode})")
    if args.raw:
        with args.raw.open("xb") as output:
            data = "".join(json.dumps(record) + "\n" for record in records)
            output.write(gzip.compress(data.encode(), mtime=0))


if __name__ == "__main__":
    main()
