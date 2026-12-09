"""Fetch stalls and data traffic advance the same hierarchy, including during IC wait."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import struct
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[3]
encode = runpy.run_path(str(ROOT / "audit/simulation/make-trace.py"))["instruction"]


def main(binary, output):
    binary = binary.resolve()
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "ic.gz"
        path.write_bytes(gzip.compress(
            encode(0x1000, 1, struct.pack("<QBB", 0x1040, 8, 0), (0,), [(1, 0)])
            + encode(0x1040, 0), mtime=0))
        for ic in (0, 1):
            argv = ["-N", "-b", "-F", f"16,16,0,0,{ic}", "-I", "9,1,64",
                    "-D", "9,1,64,1,12,2,64,3,14,4,64,8,40", path.name]
            ref = subprocess.run([binary, *argv], cwd=tmp, capture_output=True, text=True, check=True)
            log = subprocess.run([binary, *argv], cwd=tmp, capture_output=True, text=True, check=True,
                                 env=dict(os.environ, SIM_EVENT_LOG="1", SIM_CACHE_LOG="1"))
            assert ref.stdout == log.stdout and not ref.stderr
            stage = {(kind, int(seq)): int(t) for kind, t, seq in re.findall(
                r"^E (FETCH|COMPLETE|AGEN) (\d+) (\d+)$", log.stderr, re.M)}
            # First I miss takes 3+8+40. Second I miss overlaps the first
            # fetched load, which reaches L2 after the I miss has taken ownership.
            expected = ((51, 102, 62, 102, 113) if ic else (0, 0, 11, 63, 11))
            keys = [("FETCH", 0), ("FETCH", 1), ("AGEN", 0), ("COMPLETE", 0), ("COMPLETE", 1)]
            assert tuple(stage[k] for k in keys) == expected, stage
            l2 = ref.stdout.split("\nL2$:\n")[1].split("\nL3$:\n")[0]
            assert re.search(r"^\s*demand pending merges = (\d+)$", l2, re.M)[1] == str(ic)
            rows.append(dict(argv=argv, stdout=ref.stdout, stderr=log.stderr))
            print("ic", ic, expected, "shared L2 merges", ic)
        if output:
            evidence = dict(elf_sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),
                            trace_sha256=hashlib.sha256(path.read_bytes()).hexdigest(), runs=rows)
            output.write_bytes(gzip.compress(json.dumps(evidence).encode(), mtime=0))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("binary", type=Path)
    p.add_argument("--raw", type=Path)
    args = p.parse_args()
    main(args.binary, args.raw)
