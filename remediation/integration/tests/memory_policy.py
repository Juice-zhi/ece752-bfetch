"""Exercise store disambiguation and forwarding via the real simulator's issue and AGEN callbacks."""
import argparse
from dataclasses import dataclass
import gzip
import hashlib
import json
import os
from pathlib import Path
import random
import re
import runpy
import struct
import subprocess
import tempfile

ROOT = next((p for p in Path(__file__).resolve().parents if (p / "audit/simulation/make-trace.py").is_file()), Path.cwd())
encode = runpy.run_path(str(ROOT / "audit/simulation/make-trace.py"))["instruction"]
MASK = (1 << 64) - 1
BASE = 0x4000
FLAGS = ["-N", "-F", "16,16,0,0,0", "-M", "8", "-A", "4",
         "-D", "9,1,64,1,12,2,64,3,14,4,64,8,40"]


@dataclass(frozen=True)
class Access:
    kind: str
    address: int
    size: int
    address_reg: int = 0
    data_reg: int = 9

    def bytes(self):
        return {(self.address + i) & MASK for i in range(self.size)}

    def encode(self, sequence):
        pc = 0x1000 + 4 * sequence
        if self.kind == "S":
            return encode(pc, 2, struct.pack("<QBBB", self.address, self.size, 0, 0),
                          (self.address_reg, self.data_reg))
        return encode(pc, 1, struct.pack("<QBB", self.address, self.size, 0), (self.address_reg,), [(22, 0)])


def cases():
    # All traces begin with one slow ALU that produces R1 at cycle 14.
    def store(offset=0, size=8, base=1, data=9):
        return Access("S", (BASE + offset) & MASK, size, base, data)
    def load(offset=0, size=8):
        return Access("L", (BASE + offset) & MASK, size)
    yield "disjoint", [store(), load(64)]
    yield "touch-adjacent", [store(), load(8)]
    yield "one-byte-overlap", [store(), load(7)]
    yield "partial-cache-subline", [store(62, 2), load(62, 4)]
    yield "data-ready-late", [store(base=0, data=1), load(0)]
    yield "youngest-per-byte", [store(0, 8, 0), store(2, 4), load(0)]
    yield "unresolved-disjoint-ready-alias", [store(64), store(0, 8, 0), load(0)]
    yield "younger-ineligible", [load(0), store(0)]
    yield "older-unresolved-shadowed", [store(), store(0, 8, 0), load(0)]
    yield "wrap-alias", [Access("S", MASK-2, 5, 1), Access("L", 0, 2)]
    yield "wrap-disjoint", [Access("S", MASK-2, 5, 1), Access("L", 2, 4)]
    yield "wrap-load", [Access("S", 0, 2, 1), Access("L", MASK, 4)]
    rng = random.Random(752)
    for n in range(32):
        accesses = [store(rng.randrange(-9, 10), rng.choice((1, 2, 4, 8)), rng.randrange(2))
                    for _ in range(rng.randrange(1, 5))]
        accesses.insert(rng.randrange(len(accesses) + 1), load(rng.randrange(-8, 9), rng.choice((1, 2, 4, 8))))
        yield f"random-{n}", accesses


def reference(policy, accesses):
    # Enumerate actual bytes independently of the simulator's modular interval test.
    # All stores are cold, and remain buffered until after every observed AGEN.
    stores = []
    grants, data = {}, {}
    bypasses = 0
    for seq, op in enumerate(accesses, 1):
        if op.kind == "S":
            grant = 14 if 1 in (op.address_reg, op.data_reg) else 10
            stores.append((seq, grant + 1, op.bytes()))
        else:
            required = [ready for _, ready, bs in stores if policy == "conservative" or bs & op.bytes()]
            grant = max([10, *required])
            if any(ready > grant for _, ready, _ in stores):
                bypasses += 1
            for byte in op.bytes():
                producers = [s for s, ready, bs in stores if ready <= grant + 1 and byte in bs]
                data[(seq, byte)] = max(producers, default=None)
        grants[seq] = grant
    return grants, data, bypasses


def run(binary, evidence=None):
    result = []
    with tempfile.TemporaryDirectory() as d:
        trace = Path(d) / "access.gz"
        for name, accesses in cases():
            payload = encode(0x1000, 7, sources=[0], outputs=[(1, 0)])
            payload += b"".join(op.encode(i) for i, op in enumerate(accesses, 1))
            trace.write_bytes(gzip.compress(payload, mtime=0))
            for policy in ("ideal_disjoint", "conservative"):
                flags = ["--memory-disambiguation", policy, *FLAGS, trace.name]
                command = [binary, *flags]
                proc = subprocess.run(command, cwd=d, env=dict(os.environ, SIM_EVENT_LOG="1"),
                                      capture_output=True, text=True, check=True)
                expected = reference(policy, accesses)
                grants = {int(s): int(t) for t, s in re.findall(r"^E ISSUE (\d+) (\d+)$", proc.stderr, re.M) if int(s)}
                data = {(int(s), int(a)): int(producer) if producer else None for s, a, producer in
                        re.findall(r"^E LOAD_BYTE \d+ (\d+) (\d+) (?:store (\d+)|cache)$", proc.stderr, re.M)}
                bypasses = int(re.search(r"^Loads issued with an unresolved older store = (\d+)$", proc.stdout, re.M)[1])
                if (grants, data, bypasses) != expected:
                    raise AssertionError((name, policy, (grants, data, bypasses), expected))
                if f"MEMORY_DISAMBIGUATION = {policy}\n" not in proc.stdout:
                    raise AssertionError(f"Effective policy mismatch for {policy}")
                if not name.startswith("random"):
                    result.append(dict(case=name, policy=policy, trace_sha256=hashlib.sha256(trace.read_bytes()).hexdigest(),
                                       argv=flags, events=proc.stderr, cycles=int(re.search(r"^cycles\s*= (\d+)$", proc.stdout, re.M)[1])))
        invalid = subprocess.run([binary, "--memory-disambiguation", "oracle", trace.name],
                                 cwd=d, capture_output=True, text=True)
        if not invalid.returncode or "Invalid --memory-disambiguation" not in invalid.stderr:
            raise AssertionError("Ambiguous oracle label accepted")
    if evidence:
        evidence.write_bytes(gzip.compress(json.dumps(dict(binary_sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),
                                   cases=result), indent=1).encode(), mtime=0))
    print(f"{2 * len(list(cases()))} integrated memory-policy traces match independent issue and byte-source expectations")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("--evidence", type=Path)
    opts = parser.parse_args()
    run(opts.binary.resolve(), opts.evidence)
