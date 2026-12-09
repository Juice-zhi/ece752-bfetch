"""Generate class-level audit controls and ISA-grounded CBP format examples."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess

# The value field is the result recorded in the trace. The simulator calculates
# readiness, not the ALU value. A synthetic trace may begin with live-in GPRs.
CASES = {
    "slow_A": (7, (1, 65), 0),
    "slow_B": (7, (65, 1), 0),
    "slow_C": (7, (65, 65, 1), 0),
    "add_A": (0, (1, 65), 5),
    "add_B": (0, (65, 1), 5),
    "madd_C": (7, (65, 2, 1), 5),
    "independent": (0, (65, 2), 7),
}

def serialize(inst_class, regs, result):
    payload = bytearray()
    for i in range(32):
        payload += struct.pack("<QB", 0x1000 + 4*i, inst_class)
        payload += bytes([len(regs), *regs, 1, 1])
        payload += struct.pack("<Q", result)
    return bytes(payload)

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("binary", type=Path)
    ap.add_argument("output", type=Path)
    ap.add_argument("--default-config", action="store_true")
    args = ap.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    flags = [] if args.default_config else ["-F", "16,16,0,0,0"]
    for name, (cls, regs, value) in CASES.items():
        trace = args.output / (name + ".gz")
        payload = serialize(cls, regs, value)
        trace.write_bytes(gzip.compress(payload, mtime=0))
        run = subprocess.run([args.binary.resolve(), *flags, trace], check=True, capture_output=True)
        (args.output / (name + ".stdout")).write_bytes(run.stdout)
        (args.output / (name + ".stderr")).write_bytes(run.stderr)
        def metric(key):
            return int(re.search(rb"^" + key + rb"\s*= (\d+)", run.stdout, re.M)[1])
        assert metric(b"instructions") == 32
        print(json.dumps(dict(case=name, flags=flags, cycles=metric(b"cycles"),
              raw_trace_sha256=hashlib.sha256(payload).hexdigest(),
              binary_sha256=hashlib.sha256(args.binary.read_bytes()).hexdigest())))

if __name__ == "__main__":
    main()
