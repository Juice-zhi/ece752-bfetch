"""Reconstruct LDST grants from eligible demand, stride and B-Fetch requests.

Production consumes each FIFO until the first failed reservation, so observing
its visited prefix is sufficient to determine this cycle's possible grants.
"""
import argparse
from collections import Counter, defaultdict
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[3]
KINDS = ("DEMAND", "STRIDE", "BFETCH")
EVENT = re.compile(r"^E (\w+) (\d+) (\d+)$")


def reconstruct(events, width):
    by_cycle = defaultdict(lambda: defaultdict(list))
    for line in events.splitlines():
        event = EVENT.match(line)
        if event:
            k, c, value = event.groups()
            by_cycle[int(c)][k].append(int(value))
    counts, mistakes, witnesses = Counter(), [], {}
    for cycle, e in by_cycle.items():
        expected = [(kind, identity) for kind in KINDS for identity in e["READY_" + kind]][:width]
        # There are independent ALU grants in ISSUE. A demand memory grant
        # always reaches AGEN the next cycle. Keep exact identities and order.
        demand = set(by_cycle.get(cycle + 1, {}).get("AGEN", []))
        actual = [("DEMAND", seq) for seq in e["ISSUE"] if seq in demand]
        actual += [(kind, address) for kind in KINDS[1:] for address in e[kind]]
        if actual != expected:
            mistakes.append((cycle, expected, actual))
        clients = [kind for kind in KINDS if e["READY_" + kind]]
        if clients:
            key = "+".join(clients)
            counts[key] += 1
            if len(clients) >= 2 and key not in witnesses:
                witnesses[key] = {"cycle": cycle, "ready": {k: e["READY_" + k] for k in clients},
                                  "actual": actual}
    return counts, mistakes, witnesses


def run(clean, observed, output, mutant):
    # Consecutive static load PCs each follow a stable stream across iterations.
    # The mix produces trained stride requests while a previous B-Fetch walk
    # targets the same memory block. Narrow issue exposes simultaneous priority.
    generator = runpy.run_path(str(ROOT / "audit/simulation/make-trace.py"))
    rows = []
    env = {k: v for k, v in os.environ.items() if k != "SIM_EVENT_LOG"}
    with tempfile.TemporaryDirectory() as directory:
        trace = Path(directory) / "workload.gz"
        trace.write_bytes(gzip.compress(generator["make_loop"]("always-stable", True), mtime=0))
        for width in (1, 2):
            flags = ["-P", "-b", "-B", "oracle", "-L", "4", "-F", "4,4,0,1,0", "-M", str(width), "-w", "128",
                     "-K", "width=2,filter=0,probe=64", "-D", "9,1,64,1,12,2,64,3,14,4,64,8,40"]
            args = [*flags, trace.name]
            ctl = subprocess.run([clean, *args], cwd=directory, env=env, capture_output=True, check=True)
            rec = subprocess.run([observed, *args], cwd=directory, capture_output=True, check=True,
                                 env=dict(os.environ, SIM_EVENT_LOG="1"))
            if not mutant:
                assert rec.stdout == ctl.stdout
            counts, mistakes, witnesses = reconstruct(rec.stderr.decode(), width)
            print(width, dict(counts), "incorrect grants", len(mistakes), flush=True)
            rows.append(dict(width=width, flags=flags, unit_counts=counts, errors=mistakes, witnesses=witnesses,
                             events=rec.stderr.decode(), stdout=rec.stdout.decode()))
        merged = sum((Counter(r["unit_counts"]) for r in rows), Counter())
        assert merged["DEMAND+STRIDE+BFETCH"] > 0, merged
        assert merged["STRIDE+BFETCH"] > 0, merged
        if mutant:
            assert any(r["errors"] for r in rows)
        else:
            assert all(not r["errors"] for r in rows), [r["errors"][:2] for r in rows]
        if output:
            data = dict(elf_sha256=hashlib.sha256(observed.read_bytes()).hexdigest(),
                        control_sha256=hashlib.sha256(clean.read_bytes()).hexdigest(),
                        trace_sha256=hashlib.sha256(trace.read_bytes()).hexdigest(), runs=rows)
            output.write_bytes(gzip.compress(json.dumps(data).encode(), mtime=0))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("clean", type=Path)
    p.add_argument("observed", type=Path)
    p.add_argument("--raw", type=Path)
    p.add_argument("--mutant", action="store_true", help="require priority inversion to be detected")
    a = p.parse_args()
    run(a.clean.resolve(), a.observed.resolve(), a.raw, a.mutant)
