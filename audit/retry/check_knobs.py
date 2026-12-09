"""Check non-probe configuration parsing through the actual executable and sample."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[2]
REV = "2e66acc75fe64261ed25cd164c0432658b31a84f"
TRACE = "cbp2025/sample_traces/int/sample_int_trace.gz"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("binary", type=Path, help="fresh native cbp from the evidence source")
    p.add_argument("output", type=Path, help="write new .json.gz evidence file")
    opts = p.parse_args()
    exe = opts.binary.resolve()
    knobs = ("filterinit=2", "filterinit=2x", "filterinit=-1", "filterinit=8",
             "filterthr=garbage", "proeb=64")
    rows = []
    for knob in knobs:
        argv = [str(exe), "-b", "-N", "-B", "oracle", "-K",
                "brtc=4096,mht=2048,width=4,probe=64," + knob, TRACE]
        run = subprocess.run(argv, cwd=ROOT, text=True, capture_output=True)
        row = dict(knob=knob, argv=argv, stdout=run.stdout, stderr=run.stderr, exit_code=run.returncode)
        rows.append(row)
        assert run.returncode == 0
        if knob.startswith("proeb="):
            assert "Unknown B-Fetch knob" in run.stdout and "instructions =" not in run.stdout
            print(knob, "exit=0 after usage diagnostic, no simulation")
        else:
            values = {key: re.search(pattern, run.stdout, re.M).group(1) for key, pattern in
                      (("init", r"^BFETCH_FILTER_INIT = (.*)$"), ("threshold", r"^BFETCH_FILTER_THRESHOLD = (.*)$"),
                       ("eligible", r"^Retry eligible :(.*)$"), ("instructions", r"^instructions = (.*)$"))}
            assert values["instructions"] == "997301"
            print(knob, "exit=0", values)
    assert rows[0]["stdout"] == rows[1]["stdout"]
    data = dict(binary_sha256=hashlib.sha256(exe.read_bytes()).hexdigest(), trace_sha256=hashlib.sha256((ROOT/TRACE).read_bytes()).hexdigest(),
                source=REV, raw=rows)
    with opts.output.open("xb") as out:
        out.write(gzip.compress(json.dumps(data).encode(), mtime=0))


if __name__ == "__main__":
    main()
