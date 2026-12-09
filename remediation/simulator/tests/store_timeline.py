"""Check store byte forwarding, age constraints and terminal reporting through cbp."""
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
X = 0x4000


def trace(ops):
    records = []
    for i, (kind, reg, addr, size) in enumerate(ops):
        pc = 0x1000 + i * 4
        if kind == "S":
            record = encode(pc, 2, struct.pack("<QBBB", addr, size, 0, 0), (reg, 9))
        elif kind == "L":
            record = encode(pc, 1, struct.pack("<QBB", addr, size, 0), (reg,), [(10 + i, 0)])
        else:
            record = encode(pc, 7, sources=[0], outputs=[(reg, 0)])
        records.append(record)
    return gzip.compress(b"".join(records), mtime=0)


def main(binary, output):
    # Each sequence is a single fetch group at zero. Cycles are derived in
    # event-verification.md. The final two fields are SQ misses and L1 misses.
    alu = ("A", 1, 0, 0)
    loads = [
        ("eof-store", [("S", 0, X, 8)], [11], 0, 0),
        ("single-producer", [("S", 0, X, 8), ("L", 0, X, 8)], [11, 13], 0, 1),
        ("two-byte-producers", [("S", 0, X, 4), ("S", 0, X + 4, 4), ("L", 0, X, 8)],
         [11, 11, 13], 0, 1),
        ("partial-forward", [("S", 0, X, 4), ("L", 0, X, 8)], [11, 63], 1, 1),
        ("younger-store", [("L", 0, X, 8), ("S", 0, X, 8)], [63, 11], 1, 1),
        ("unknown-older-store", [alu, ("S", 1, X, 8), ("L", 0, X + 64, 8)], [14, 15, 68], 1, 2),
        ("fully-forward-late-store", [alu, ("S", 1, X, 8), ("L", 0, X, 8)], [14, 15, 17], 0, 1),
        ("line-straddle", [("S", 0, X + 62, 2), ("L", 0, X + 62, 4)], [11, 64], 1, 2),
    ]
    rows = []
    with tempfile.TemporaryDirectory() as directory:
        for name, ops, completion, sqmiss, l1miss in loads:
            path = Path(directory) / "trace.gz"
            path.write_bytes(trace(ops))
            args = ["-N", "-F", "16,16,0,0,0", "-M", "4", "-A", "4", "-D",
                    "9,1,64,1,12,2,64,3,14,4,64,8,40", path.name]
            run = subprocess.run([binary, *args], env=dict(os.environ, SIM_EVENT_LOG="1"), cwd=directory,
                                 capture_output=True, text=True, check=True)
            done = {int(seq): int(at) for at, seq in
                    re.findall(r"^E COMPLETE (\d+) (\d+)(?:\s|$)", run.stderr, re.M)}
            cycles = int(re.search(r"^cycles\s*= (\d+)$", run.stdout, re.M)[1])
            sq = int(re.search(r"^Number of loads that miss in SQ: (\d+) ", run.stdout, re.M)[1])
            l1 = int(re.search(r"\nL1\$:\n\s*accesses\s*= \d+\n\s*misses\s*= (\d+)", run.stdout)[1])
            want = (dict(enumerate(completion)), max(completion), sqmiss, l1miss)
            actual = (done, cycles, sq, l1)
            assert actual == want, (name, actual, want, run.stderr)
            if name == "eof-store":
                section = run.stdout.split("\nL1$:\n", 1)[1].split("\nL2$:", 1)[0]
                assert "pending lookups = 1\n" in section and "pending fills = 0\n" in section
            rows.append(dict(case=name, argv=args, input_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                             stdout=run.stdout, events=run.stderr))
    if output:
        data = dict(elf_sha256=hashlib.sha256(binary.read_bytes()).hexdigest(), runs=rows)
        output.write_bytes(gzip.compress(json.dumps(data).encode(), mtime=0))
    print(f"{len(rows)} store forwarding and EOF timing cases pass")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("binary", type=Path)
    p.add_argument("--raw", type=Path)
    a = p.parse_args()
    main(a.binary.resolve(), a.raw)
