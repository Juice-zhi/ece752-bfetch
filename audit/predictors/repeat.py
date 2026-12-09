"""Repeat a small frozen-binary diagnostic on the bundled FP sample. Run from repo root."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from parse_logs import parse


def digest(data):
    return hashlib.sha256(data).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    binary = Path("bin/cbp_runlts_v5")
    trace = Path("cbp2025/sample_traces/fp/sample_fp_trace.gz")
    experiments = [
        ("core-0", "core", 0, None, 8),
        ("off", None, 0, None, 3),
        ("core-64", "core", 64, None, 4),
        ("tournament", "tournament", 0, None, 2),
        ("oracle", "oracle", 0, None, 2),
        ("allocator-85", "core", 0, "85", 3),
        ("allocator-170", "core", 0, "170", 3),
    ]
    records = []
    reports = {}
    for name, mode, period, perturb, repeats in experiments:
        cmd = [str(binary), "-b", "-N"]
        if mode:
            cmd += ["-B", mode, "-K", f"brtc=4096,mht=2048,width=4,probe={period}"]
        cmd.append(str(trace))
        env = dict(os.environ)
        if perturb is not None:
            env["MALLOC_PERTURB_"] = perturb
        for repeat in range(1, repeats + 1):
            run = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True)
            fields = parse(run.stdout.decode())
            if run.returncode or fields["instructions"] != "997741":
                raise RuntimeError((cmd, run.returncode, run.stderr))
            hashes = {key: digest(data) for key, data in (("stdout",run.stdout),("stderr",run.stderr))}
            for key,data in (("stdout",run.stdout),("stderr",run.stderr)):
                reports[hashes[key]] = data.decode()
            record = dict(case=name, repeat=repeat, argv=cmd, MALLOC_PERTURB_=perturb,
                          returncode=run.returncode, **hashes)
            record.update({k: fields[k] for k in ("cycles","cond_misp","bf_lookaheads","bf_issued")})
            records.append(record)
            print(name, repeat, *(record[k] for k in ("cycles","cond_misp","bf_lookaheads","bf_issued")), flush=True)
    doc = dict(host=platform.platform(), binary=digest((ROOT / binary).read_bytes()),
               trace=digest((ROOT / trace).read_bytes()), reports=reports, runs=records)
    args.output.write_bytes(gzip.compress(json.dumps(doc, sort_keys=True).encode(), mtime=0))


if __name__ == "__main__":
    main()
