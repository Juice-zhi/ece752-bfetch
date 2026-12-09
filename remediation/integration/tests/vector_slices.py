"""Check memory extents, forwarding and same-register slice dependencies through cbp's event stream."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import tempfile

X = 0x4034
FLAGS = ["-N", "-F", "16,16,0,0,0", "-M", "8", "-A", "4",
         "-D", "9,1,64,1,12,2,64,3,14,4,64,8,40"]


def instruction(pc, kind, inputs, outputs, extra=b""):
    values = bytearray()
    for reg, words in outputs:
        assert len(words) == (2 if 32 <= reg < 64 else 1)
        values += struct.pack("<" + "Q" * len(words), *words)
    return (struct.pack("<QB", pc, kind) + extra + bytes([len(inputs), *inputs, len(outputs)])
            + bytes(reg for reg, words in outputs) + values)


def store(pc, addr, size, data=9):
    return instruction(pc, 2, [0, data], [], struct.pack("<QBBB", addr, size, 0, 0))


def load(pc, addr, size, inputs, outputs, writeback=False):
    return instruction(pc, 1, inputs, outputs, struct.pack("<QBB", addr, size, writeback))


def cases():
    # Three memory uops in the CBP projection of one 16-byte pair. R32 occupies
    # eight bytes. R33's two emitted pieces occupy four bytes each.
    pair = load(0x1004, X, 16, [0], [(32, (10, 0)), (33, (20, 21))])
    later_store = store(0x1008, X+128, 8, data=33)
    final_read = load(0x100c, X+128, 8, [0], [(1, (20,))])
    yield "mixed-pair-consumer", [store(0x1000, X+12, 4), pair, later_store, final_read]
    # All 796 non-divisible bundled INT records have this reversed destination shape.
    reversed_pair = load(0x1004, X, 16, [0], [(32, (10, 11)), (33, (20, 0))])
    yield "int-sample-shape", [store(0x1000, X+4, 4), reversed_pair, store(0x1008, X+128, 8, data=32)]
    yield "separate-destinations", [store(0x1000, X, 8), pair, store(0x1008, X+128, 8, data=32)]
    # Younger full-register overwrite should replace every slice of the older vector result.
    yield "whole-register-waw", [store(0x1000, X+12, 4), pair,
                                 instruction(0x1008, 0, [], [(33, (3, 0))]), later_store]
    # The two pieces read the same *entering* register. There is no RAW from one sibling to the other.
    yield "read-modify-write", [instruction(0x1000, 0, [32], [(32, (10, 21))]),
                                store(0x1004, X+128, 8, data=32)]
    yield "post-index", [instruction(0x1000, 7, [0], [(1, (X,))]),
                         load(0x1004, X, 16, [1], [(1, (X+16,)), (32, (10, 21))], True),
                         load(0x1008, X+16, 8, [1], [(2, (1,))])]


def verify(name, policy, events):
    ev = {(kind, int(s)): int(t) for kind, t, s in
          re.findall(r"^E (ISSUE|AGEN|COMPLETE|RETIRE) (\d+) (\d+)$", events, re.M)}
    sources = {}
    for seq, addr, src in re.findall(r"^E LOAD_BYTE \d+ (\d+) (\d+) (.+)$", events, re.M):
        k = (int(seq), int(addr))
        if k in sources:
            raise AssertionError((name, "repeated byte", k))
        sources[k] = src
    def expect(label, actual, expected):
        if actual != expected:
            raise AssertionError((name, policy, label, actual, expected))
    if name in ("mixed-pair-consumer", "separate-destinations", "whole-register-waw"):
        stored = range(X, X+8) if name == "separate-destinations" else range(X+12, X+16)
        reference = {(seq, a): "store 0" if a in stored else "cache"
                     for seq, span in enumerate((range(X, X+8), range(X+8, X+12), range(X+12, X+16)), 1)
                     for a in span}
        actual = {k: v for k, v in sources.items() if k[0] in (1, 2, 3)}
        expect("exact bytes and owners", actual, reference)
    if name == "int-sample-shape":
        slices = (range(X, X+4), range(X+4, X+8), range(X+8, X+16))
        reference = {(seq, a): "store 0" if seq == 2 else "cache"
                     for seq, span in enumerate(slices, 1) for a in span}
        expect("exact bytes and owners", sources, reference)
        expect("one R32 result pending", ev["COMPLETE", 2] < ev["COMPLETE", 1], True)
        expect("consumer of R32 waits for both", ev["ISSUE", 4], max(ev["COMPLETE", 2], ev["COMPLETE", 1]))
    elif name == "mixed-pair-consumer":
        expect("one slice forwarded while other pending", ev["COMPLETE", 3] < ev["COMPLETE", 2], True)
        expect("store uses entire R33", ev["ISSUE", 4], max(ev["COMPLETE", 2], ev["COMPLETE", 3]))
        expect("younger load obtained published bytes", {sources[5, a] for a in range(X+128, X+136)}, {"store 4"})
    elif name == "separate-destinations":
        expect("R32 independent of R33", ev["ISSUE", 4], ev["COMPLETE", 1])
        expect("R33 still pending", ev["COMPLETE", 3] > ev["ISSUE", 4], True)
    elif name == "whole-register-waw":
        expect("younger WAW replaced entire R33", ev["ISSUE", 5], ev["COMPLETE", 4])
        expect("older R33 pending", ev["ISSUE", 5] < ev["COMPLETE", 2], True)
    elif name == "read-modify-write":
        expect("siblings use entering map", ev["ISSUE", 1], ev["ISSUE", 0])
        expect("consumer waits for both", ev["ISSUE", 2], max(ev["COMPLETE", 0], ev["COMPLETE", 1]))
    elif name == "post-index":
        expect("all read old base", [ev["ISSUE", s] for s in (1, 2, 3)], [ev["COMPLETE", 0]] * 3)
        expect("new address ready independently of vector", ev["ISSUE", 4], ev["COMPLETE", 3])
        expect("data still pending", ev["ISSUE", 4] < ev["COMPLETE", 2], True)


def run(binary, output=None, legacy=False):
    records = []
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "input.gz"
        for name, ops in cases():
            path.write_bytes(gzip.compress(b"".join(ops), mtime=0))
            for policy in ("ideal_disjoint", "conservative"):
                argv = ["--memory-disambiguation", policy, *FLAGS, path.name]
                p = subprocess.run([binary, *argv], cwd=tmp, env={**os.environ, "SIM_EVENT_LOG": "1"},
                                   capture_output=True, text=True, check=True)
                mismatch = None
                try:
                    verify(name, policy, p.stderr)
                except AssertionError as error:
                    mismatch = error.args[0]
                    if not legacy:
                        raise
                expected_legacy = {"mixed-pair-consumer": "store uses entire R33",
                                   "int-sample-shape": "consumer of R32 waits for both",
                                   "read-modify-write": "siblings use entering map"}
                if legacy and (mismatch[2] if mismatch else None) != expected_legacy.get(name):
                    raise AssertionError(("unexpected negative control", name, policy, mismatch))
                records.append(dict(case=name, policy=policy, argv=argv, events=p.stderr, mismatch=mismatch,
                                    input_sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
    if output:
        output.write_bytes(gzip.compress(json.dumps(dict(binary_sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),
                                                          runs=records)).encode(),mtime=0))
    if legacy:
        print("Six original rename failures reproduced; six independent controls pass")
        return
    print("12 integrated vector extent, consumer readiness, WAW and post-index replays passed")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("binary", type=Path)
    p.add_argument("--evidence", type=Path)
    p.add_argument("--expect-legacy", action="store_true",
                   help="check for the six specific counterexamples on native milestone 4ee7d20")
    a = p.parse_args()
    run(a.binary.resolve(), a.evidence, a.expect_legacy)
