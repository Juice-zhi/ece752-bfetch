"""Measure direction misses separately from redirect cycles on branches to pc+4."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess
import tempfile


def branch(pc, kind, taken, target=0):
    # An actually not-taken branch encodes no taken target.
    return struct.pack("<QBB", pc, kind, taken) + (struct.pack("<Q", target) if taken else b"") + b"\0\0"


def check(binary, checkpoint):
    pc = 0x1000
    rows = []
    failures = []
    with tempfile.TemporaryDirectory() as tmp:
        for warm in (False, True):
            # Trained context repeats not-taken at the same PC, returning via
            # a direct branch. WINDOW=1 makes both outcomes visible on return.
            prefix = (branch(pc, 3, False) + branch(pc + 4, 4, True, pc)) * 64 if warm else b""
            observations = {}
            for case, tail in (("prefix", b""), ("not-taken", branch(pc, 3, False)),
                               ("taken-fallthrough", branch(pc, 3, True, pc + 4)),
                               ("taken-far", branch(pc, 3, True, pc + 64))):
                if not prefix and not tail:
                    observations[case] = (0, 0)
                    continue
                trace = Path(tmp) / "input.gz"
                blob = gzip.compress(prefix + tail, mtime=0)
                trace.write_bytes(blob)
                argv = ["-w", "1", "-N", "-F", "8,8,0,0,0", trace.name]
                report = subprocess.run([binary, *argv], cwd=tmp, text=True,
                                        capture_output=True, check=True)
                miss = re.findall(r"^CondDirect\s+\d+\s+(\d+)", report.stdout, re.MULTILINE)
                wp = re.findall(r"^CycWP\s+= (\d+)", report.stdout, re.MULTILINE)
                if len(miss) != 1 or len(wp) != 1:
                    raise ValueError(report.stdout)
                observations[case] = (int(miss[0]), int(wp[0]))
                rows.append(dict(warm=warm, case=case, argv=argv, sha256=hashlib.sha256(blob).hexdigest(),
                                 stdout=report.stdout, stderr=report.stderr))
            def delta(case):
                return tuple(a-b for a, b in zip(observations[case], observations["prefix"]))
            nt = delta("not-taken")
            fall = delta("taken-fallthrough")
            far = delta("taken-far")
            print("warm", warm, "incremental (direction misses, wrong-path cycles)",
                  "not-taken", nt, "taken-fallthrough", fall, "taken-far", far)
            # The three tails begin with identical predictor state. For the
            # two taken tails correctness must agree, independently of where
            # they land. A correctly predicted successor needs no redirect.
            if fall[0] != far[0] or fall[1] != 0 or nt[0] + far[0] != 1:
                failures.append(warm)
            if not checkpoint:
                if far[0] != int(warm) or (far[1] > 0) != bool(far[0]):
                    raise RuntimeError("fixture did not exercise both predicted directions")
                if (nt[1] > 0) != bool(nt[0]):
                    raise RuntimeError("unexpected not-taken redirect")
    if failures != ([False, True] if checkpoint else []):
        raise RuntimeError(f"unexpected mismatch set {failures}")
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("--checkpoint", action="store_true")
    parser.add_argument("--raw", type=Path)
    a = parser.parse_args()
    elf = a.binary.resolve()
    sha = hashlib.sha256(elf.read_bytes()).hexdigest()
    print("elf_sha256", sha)
    records = check(elf, a.checkpoint)
    if a.raw:
        a.raw.write_bytes(gzip.compress(json.dumps(dict(elf_sha256=sha, runs=records)).encode(), mtime=0))
