"""Full-executable differential test for a restricted, independently solvable core.

All instructions fit one fetch bundle and the window. I$ and prefetch are off.
All four possible lines map to different sets. Every cold miss traverses three
levels and hits never enter a lower level. This permits a direct cycle scan and
one dictionary of data-availability times, independent of production queues.
"""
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

ROOT = Path(__file__).resolve().parents[3]
encode = runpy.run_path(str(ROOT / "audit/simulation/make-trace.py"))["instruction"]


@dataclass(frozen=True)
class Op:
    source: int
    dest: int
    line: int | None = None
    alu_latency: int = 4

    def encode(self, index):
        pc = 0x1000 + 4 * index
        src = [self.source] if self.source else [0]
        if self.line is None:
            return encode(pc, 7 if self.alu_latency == 4 else 0, sources=src, outputs=[(self.dest, 0)])
        return encode(pc, 1, struct.pack("<QBB", 0x4000 + 64 * self.line, 8, 0),
                      src, [(self.dest, 0)])


def solve(ops, lanes, bandwidth):
    # Bind a source to the most recent preceding writer in trace order. A
    # younger writer completing earlier cannot alter an older reader's input.
    writers, sources, ready_by = {}, [], {-1: 0}
    for index, op in enumerate(ops):
        sources.append(writers.get(op.source, -1))
        writers[op.dest] = index
    remaining = list(enumerate(ops))
    data_by, used_slots, events = {}, set(), []
    cycle = 10  # fetch at 0, PIPELINE_FILL_LATENCY=10
    while remaining:
        issued = {True: 0, False: 0}
        for index, op in remaining[:]:
            load = op.line is not None
            if ready_by.get(sources[index], float("inf")) > cycle:
                continue
            if issued[load] == (lanes if load else 2):
                continue
            issued[load] += 1
            remaining.remove((index, op))
            if load:
                request = cycle + 1  # AGEN
                if op.line not in data_by:
                    arrival = request + 1 + 3 + 8
                    start = arrival
                    if bandwidth:
                        slot = arrival // bandwidth
                        while slot in used_slots:
                            slot += 1
                        used_slots.add(slot)
                        start = max(start, slot * bandwidth)
                    data_by[op.line] = start + 40
                done = max(request + 1, data_by[op.line])
            else:
                done = cycle + op.alu_latency
            ready_by[index] = done
            events.append([index, cycle, done])
        cycle += 1
    return {"cycles": max(ready_by.values()), "loads": sum(o.line is not None for o in ops),
            "l1_misses": len(data_by), "issues": events}


def cases():
    yield "delayed-older-demand", [Op(0, 1), Op(1, 2, 0), Op(0, 3, 0)], 1, 0
    yield "ordered-control", [Op(0, 1), Op(0, 2, 0), Op(1, 3, 0)], 1, 0
    yield "same-cycle-independent-fills", [Op(0, 1, 0), Op(0, 2, 1), Op(2, 3)], 2, 0
    yield "overwritten-producer", [Op(0, 1), Op(1, 2), Op(0, 1, alu_latency=1), Op(1, 3)], 1, 0
    for seed in range(80):
        rng = random.Random(seed)
        count = rng.randint(4, 15)
        ops = [Op(rng.choice([0, rng.randrange(i)]), i,
                  rng.randrange(4) if rng.random() < 0.7 or i == 1 else None)
               for i in range(1, count + 1)]
        yield f"seed-{seed}", ops, rng.choice([1, 2, 4]), rng.choice([0, 7, 20])


def metric(stdout, pattern):
    matches = re.findall(pattern, stdout, re.MULTILINE)
    if len(matches) != 1:
        raise ValueError((pattern, matches))
    return int(matches[0])


def test(binary, checkpoint=False):
    failures, rows = [], []
    env = {k: v for k, v in os.environ.items() if k != "SIM_EVENT_LOG"}
    with tempfile.TemporaryDirectory() as directory:
        trace = Path(directory) / "trace.gz"
        for name, ops, lanes, bandwidth in cases():
            trace.write_bytes(gzip.compress(b"".join(o.encode(i) for i, o in enumerate(ops)), mtime=0))
            args = ["-N", "-F", "16,16,0,0,0", "-M", str(lanes), "-A", "2",
                    "-W", str(bandwidth), "-D", "9,1,64,1,12,2,64,3,14,4,64,8,40", trace.name]
            result = subprocess.run([binary, *args], cwd=directory, env=env, capture_output=True, text=True, check=True)
            exp = solve(ops, lanes, bandwidth)
            if not checkpoint:
                observed = subprocess.run([binary, *args], cwd=directory, capture_output=True, text=True, check=True,
                                          env=dict(os.environ, SIM_EVENT_LOG="1"))
                assert not result.stderr and observed.stdout == result.stdout, name
                events = {}
                for line in observed.stderr.splitlines():
                    match = re.match(r"^E (ISSUE|AGEN|COMPLETE|RETIRE) (\d+) (\d+)(?:\s|$)", line)
                    if match:
                        kind, cycle, seq = match.groups()
                        key = (int(seq), kind)
                        assert key not in events, (name, key)
                        events[key] = int(cycle)
                retirement = 0
                wanted = {}
                for seq, issue, done in sorted(exp["issues"]):
                    retirement = max(retirement, done)
                    wanted[seq, "ISSUE"] = issue
                    wanted[seq, "COMPLETE"] = done
                    wanted[seq, "RETIRE"] = retirement
                    if ops[seq].line is not None:
                        wanted[seq, "AGEN"] = issue + 1
                assert events == wanted, (name, set(wanted.items()) ^ set(events.items()))
            else:
                observed = None
            l1 = result.stdout.split("\nL1$:\n")[1].split("\nL2$:", 1)[0]
            actual = dict(cycles=metric(result.stdout, r"^cycles\s*= (\d+)$"),
                          loads=metric(result.stdout, r"^Number of loads: (\d+)$"),
                          l1_misses=metric(l1, r"^\s*misses\s*= (\d+)$"))
            assert metric(result.stdout, r"^instructions\s*= (\d+)$") == len(ops)
            if any(actual[k] != exp[k] for k in actual):
                failures.append(name)
            rows.append(dict(case=name, argv=args, input_sha256=hashlib.sha256(trace.read_bytes()).hexdigest(),
                             expected=exp, actual=actual, stdout=result.stdout,
                             trace_events=observed.stderr if observed else None))
    if checkpoint:
        assert "delayed-older-demand" in failures and "ordered-control" not in failures, failures
    else:
        assert not failures, [(r["case"], r["expected"], r["actual"]) for r in rows if r["case"] in failures][:10]
    return dict(elf_sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),
                checkpoint=checkpoint, tests=len(rows), mismatches=failures, runs=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("--checkpoint", action="store_true", help="require the original ordering defect")
    parser.add_argument("--raw", type=Path, help="optional gzip JSON evidence")
    a = parser.parse_args()
    record = test(a.binary.resolve(), a.checkpoint)
    if a.raw:
        a.raw.write_bytes(gzip.compress(json.dumps(record).encode(), mtime=0))
    print(f"{record['tests']} cases, {len(record['mismatches'])} disagree with the cycle oracle")
    for row in record["runs"][:3]:
        print(row["case"], "expected", row["expected"], "observed", row["actual"])
