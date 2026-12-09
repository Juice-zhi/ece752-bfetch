"""Replay Task 3D's four byte-identical five-record inputs on the integrated core."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
FORENSIC = ROOT / "forensic/cache"
NAMES = ("ordered", "adjacent", "forward", "independent")


def check(binary, output):
    historical = json.loads((FORENSIC / "evidence/single-store.json").read_text())
    rows = []
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        (work / "store-path").mkdir()
        (work / "store-path/cbp").symlink_to(binary)
        # Use the preserved generator unmodified. Only its four input files are
        # used here. The old diagnostic environment flag has no integrated effect.
        subprocess.run([sys.executable, FORENSIC / "single-store.py", work, work],
                       check=True, stdout=subprocess.DEVNULL)
        for case in NAMES:
            trace = work / f"one-{case}.gz"
            digest = hashlib.sha256(trace.read_bytes()).hexdigest()
            if digest != historical[case + "-exec"]["input_sha256"]:
                raise ValueError(f"Changed forensic input {case}")
            for policy in ("conservative", "ideal_disjoint"):
                args = ["--memory-disambiguation", policy, "-F", "16,16,1,1,0", trace.name]
                run = subprocess.run([binary, *args], cwd=work, capture_output=True, text=True, check=True,
                                     env={**os.environ, "SIM_EVENT_LOG": "1"})
                events = {(name, int(seq)): int(cycle) for name, cycle, seq in
                          re.findall(r"^E (AGEN|COMPLETE|RETIRE) (\d+) (\d+)$", run.stderr, re.M)}
                store_ready, store_retire = events["AGEN", 3], events["RETIRE", 3]
                load_agen, load_done = events["AGEN", 4], events["COMPLETE", 4]
                byte_sources = re.findall(r"^E LOAD_BYTE \d+ 4 \d+ (.*)$", run.stderr, re.M)
                # Cold allocation takes 3+12+50+150=215 cycles from store AGEN.
                # The dependent non-overlapping load starts after the older miss
                # returns at 227 and gets resident data in three cycles. Both
                # adjacent loads merge with a pending allocation. Same bytes forward.
                expected_agen = 228 if case == "ordered" else 13
                if case in ("independent", "adjacent") and policy == "ideal_disjoint":
                    expected_agen = 12
                expected_done = {"ordered": 231, "adjacent": 227, "forward": 14, "independent": 227}[case]
                wanted = (12, 12 if case == "independent" else 227, expected_agen, expected_done,
                          ["store 3" if case == "forward" else "cache"] * 8)
                seen = (store_ready, store_retire, load_agen, load_done, byte_sources)
                if seen != wanted:
                    raise AssertionError((case, policy, seen, wanted))
                rows.append(dict(case=case, policy=policy, trace_sha256=digest, argv=args, events=run.stderr))
    if output:
        output.write_bytes(gzip.compress(json.dumps(dict(binary_sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),
                                                          runs=rows)).encode(), mtime=0))
    print("8 forensic store replays match independent AGEN, forwarding, completion and retirement expectations")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("binary", type=Path)
    p.add_argument("--evidence", type=Path)
    args = p.parse_args()
    check(args.binary.resolve(), args.evidence)
