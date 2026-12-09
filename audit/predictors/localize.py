"""Reduce the setup-allocation perturbation to a small, independently sufficient range."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
from parse_logs import parse


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("scratch", type=Path)
    args = ap.parse_args()
    tmp = args.scratch.resolve()
    tmp.mkdir(exist_ok=False)
    so = tmp / "fill.so"
    subprocess.run(["g++", "-std=c++17", "-fPIC", "-shared", "-O2",
                    "audit/predictors/allocation_fill.cc", "-o",str(so)], cwd=ROOT, check=True)
    trace = "cbp2025/sample_traces/fp/sample_fp_trace.gz"
    prefix = tmp / "fp10k.gz"
    subprocess.run([sys.executable, "audit/predictors/trace_prefix.py", trace, "10000", str(prefix)],
                   cwd=ROOT, check=True)
    binary = ROOT / "bin/cbp_runlts_v5"
    logs = []
    def capture(start, end, full=False):
        cmd = [str(binary), "-b","-N","-B","core","-K","brtc=4096,mht=2048,width=4,probe=0",
               trace if full else str(prefix)]
        env = dict(os.environ, LD_PRELOAD=str(so), AUDIT_FILL="1",
                   AUDIT_OFFSET=str(start), AUDIT_LENGTH=str(end-start))
        run = subprocess.run(cmd, cwd=ROOT, env=env, check=True, capture_output=True, text=True)
        assert "audit_filled_allocations=1" in run.stderr
        d = parse(run.stdout)
        signature = [int(d[k]) for k in ("instructions","cycles","cond_misp","bf_lookaheads","bf_issued")]
        logs.append(dict(start=start, end=end, full=full, stdout=run.stdout, stderr=run.stderr,
                         argv=cmd, signature=signature))
        print(start, end, "full" if full else "prefix", signature, flush=True)
        return hashlib.sha256(run.stdout.encode()).hexdigest()
    base = capture(0,0)
    start, end = 0, 25000
    target = capture(start,end)
    assert base != target
    while end - start > 1:
        mid = (start + end) // 2
        # Preserve the whole prefix-report difference as long as possible.
        left = capture(start, mid)
        if left == target:
            end = mid
            continue
        right = capture(mid, end)
        if right == target:
            start = mid
            continue
        break
    capture(start, end, full=True)
    (tmp / 'reports.json.gz').write_bytes(gzip.compress(json.dumps(logs).encode(), mtime=0))


if __name__ == "__main__":
    main()
