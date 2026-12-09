"""Check the published WaveDrom columns against actual cache/driver events."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

from core_timeline import cases

HERE = Path(__file__).resolve().parent
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("binary", type=Path)
parser.add_argument("--record", type=Path)
args = parser.parse_args()
binary = args.binary.resolve()
name, ops, lanes, _ = next(cases())
source = gzip.compress(b"".join(op.encode(i) for i, op in enumerate(ops)), mtime=0)
opts = ["-N", "-F", "16,16,0,0,0", "-M", str(lanes), "-A", "2", "-W", "0",
        "-D", "9,1,64,1,12,2,64,3,14,4,64,8,40", "trace.gz"]
with tempfile.TemporaryDirectory() as tmp:
    (Path(tmp) / "trace.gz").write_bytes(source)
    env = {k: v for k, v in os.environ.items() if k not in ("SIM_EVENT_LOG", "SIM_CACHE_LOG")}
    plain = subprocess.run([binary, *opts], cwd=tmp, env=env, capture_output=True, text=True, check=True)
    observed = subprocess.run([binary, *opts], cwd=tmp, env=dict(env, SIM_EVENT_LOG="1", SIM_CACHE_LOG="1"),
                              capture_output=True, text=True, check=True)
assert observed.stdout == plain.stdout and not plain.stderr
tokens = [line.split() for line in observed.stderr.splitlines()]
cache = [t for t in tokens if t[0] == "C"]
core = [t for t in tokens if t[:2] in (["E", "ISSUE"], ["E", "AGEN"], ["E", "COMPLETE"])]
wave = json.loads((HERE.parent / "diagrams/same-line.json").read_text())["signal"]
columns = list(map(int, wave[0]["data"]))

def labels(name):
    signal = next(s for s in wave if s["name"] == name)
    data = iter(signal["data"])
    return [(cycle, next(data)) for cycle, code in zip(columns, signal["wave"]) if code == "="]

for label, seq in (("Younger independent", "2"), ("Older dependent", "1")):
    timeline = [(int(t), {"ISSUE": "grant", "AGEN": "request"}[kind])
                for _, kind, t, n in core if n == seq and kind in ("ISSUE", "AGEN")]
    assert timeline == labels(label), (timeline, labels(label))
starts = [(int(t[-1]), "start") for t in cache if t[1] == "MEM"]
fills = [(int(t[2]), "data") for t in cache if t[1] == "FILL" and t[3] == "3"]
assert starts + fills == labels("Expected memory")
completed = {int(t) for _, kind, t, n in core if kind == "COMPLETE" and n in ("1", "2")}
assert len(completed) == 1 and [(completed.pop(), "both")] == labels("Corrected completion")
assert [(int(t[2]), int(t[3])) for t in cache if t[1] == "MERGE"] == [(16, 3)]
record = {"name": name, "binary_sha256": hashlib.sha256(binary.read_bytes()).hexdigest(),
          "input_sha256": hashlib.sha256(source).hexdigest(), "args": opts,
          "stdout_sha256_logged_and_unlogged": hashlib.sha256(plain.stdout.encode()).hexdigest(),
          "events": observed.stderr.splitlines()}
if args.record:
    args.record.write_text(json.dumps(record, indent=2) + "\n")
print("PASS rendered figure: load grants/requests, memory start, L1 fill and both completions")
