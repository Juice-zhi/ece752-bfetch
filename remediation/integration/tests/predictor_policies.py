"""Resolve an independent young branch while an older load blocks retirement."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import runpy
import struct
import subprocess as sp
import tempfile

ROOT = Path(__file__).resolve().parents[3]
encode = runpy.run_path(str(ROOT / "audit/simulation/make-trace.py"))["instruction"]


def run(exe, output):
    load = encode(0x1000, 1, struct.pack("<QBB", 0x8000, 8, 0), (), [(1, 7)])
    data = load + b"".join(encode(pc, 3, bytes([0]), sources, ()) for pc, sources in
                           [(0x1004, ()), (0x1008, (1,)), (0x100c, ())])
    rows = []
    with tempfile.TemporaryDirectory() as d:
        trace = Path(d) / "policy.gz"
        trace.write_bytes(gzip.compress(data, mtime=0))
        for history in ("resolved-prefix", "cbp-fetch"):
            for training in ("retirement", "resolved-prefix"):
                args = ["-b", "-N", "-B", "tournament", "--core-history", history, "--bfetch-training", training, str(trace)]
                r = sp.run([exe,*args], env={**os.environ,"SIM_EVENT_LOG":"1"}, text=True, capture_output=True, check=True)
                events = {}
                for line in r.stderr.splitlines():
                    if line.startswith("E "):
                        _, kind, cycle, seq, *_ = line.split()
                        if kind in ("CORE_HISTORY","PRED_TRAIN","BF_TRAIN","FETCH","RETIRE","COMPLETE"):
                            assert (kind,int(seq)) not in events
                            events[kind,int(seq)] = int(cycle)
                for seq in (1,2,3):
                    assert events["PRED_TRAIN",seq] == events["COMPLETE",seq]
                    prefix = max(events["COMPLETE",i] for i in range(1,seq+1))
                    assert events["CORE_HISTORY",seq] == (prefix if history == "resolved-prefix" else events["FETCH",seq])
                    assert events["BF_TRAIN",seq] == (events["RETIRE",seq] if training == "retirement" else prefix)
                assert events["COMPLETE",3] < events["COMPLETE",2]
                assert events["COMPLETE",1] < events["RETIRE",1]
                rows.append(dict(args=args, stdout=r.stdout, events=r.stderr.splitlines()))
                print(history, training, "early branch 1 fetch/train/history/B-Fetch/retire",
                      [events[k,1] for k in ("FETCH","PRED_TRAIN","CORE_HISTORY","BF_TRAIN","RETIRE")],
                      "younger branch 3 train/history", [events[k,3] for k in ("PRED_TRAIN","CORE_HISTORY")])
        for opts in (["-B","core"], ["-B","oracle","-K","shadow=1"]):
            args = ["--core-history","cbp-fetch", *opts, str(trace)]
            r = sp.run([exe,*args], text=True, capture_output=True)
            assert r.returncode != 0 and "cannot seed" in r.stderr and "CORE_HISTORY" not in r.stderr
            rows.append(dict(args=args, stdout=r.stdout, stderr=r.stderr, exit=r.returncode))
    if output:
        output.write_bytes(gzip.compress(json.dumps(dict(
            sha256=hashlib.sha256(Path(exe).read_bytes()).hexdigest(), source_data_sha256=hashlib.sha256(data).hexdigest(),
            records=rows)).encode(), mtime=0))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("simulator", type=Path)
    p.add_argument("--record", type=Path)
    a = p.parse_args()
    run(a.simulator.resolve(), a.record)
