"""Require the async regression to reject individually reintroduced boundary faults."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess as sp
import tempfile

ROOT = Path(__file__).resolve().parents[3]
CBP = ROOT / "cbp2025"
# Compile success followed by the intended diagnostic is required for each fault.
CASES = [
    ("private-seed-escape", "cbp2016_tage_sc_l.h",
     "walk.scratch.HistoryUpdate(pc, brtype, taken, taken, next_pc, walk.hist);",
     "walk.scratch.HistoryUpdate(pc, brtype, taken, taken, next_pc, walk.hist);\n"
     "            const_cast<cbp_hist_t&>(active_hist).seed = walk.hist.seed;", "a == b && b == c"),
    ("stale-loop-owner", "cbp2016_tage_sc_l.h", "if (brtype == 1) owner.predict(pc, active_hist);",
     "if (brtype == 1) owner = scratch;", "p.active_hist.ltable[ai].CurrentIter == 2"),
    ("live-local-history", "lib/bfetch.h", "dir = tournament.predict(w.ghist, lh);",
     "dir = tournament.predict(w.ghist, tournament.local_history(w.pc));", "e.walk && e.walk->pc == B"),
    ("dynamic-owner-erasure", "lib/bfetch.h", "predictions.front().seq != seq ||",
     "", "rejected && e.predictions.size() == 1"),
]


def main(output):
    rows = []
    with tempfile.TemporaryDirectory() as dirname:
        work = Path(dirname)
        src = work / "cbp2025"
        shutil.copytree(CBP, src, ignore=shutil.ignore_patterns("*.o", "*.d", "*.a", "cbp", "cbp_runlts", "sample_traces"))
        compiler = os.environ.get("CXX", "g++")
        cmd = [compiler, "-std=c++17", "-O2", "-fno-access-control", "-I", src, "-I", src/"lib",
               "-I", ROOT/"remediation/predictors/tests", Path(__file__).with_name("predictor_timing.cc"), "-o", work/"test"]
        for name, filename, old, new, required in [("clean", None, "", "", ""), *CASES]:
            if filename:
                p = src / filename
                original = p.read_text()
                assert original.count(old) == 1, name
                p.write_text(original.replace(old, new))
            sp.run(cmd, check=True)
            r = sp.run([work/"test"], capture_output=True, text=True)
            assert r.returncode == bool(filename) and required in r.stderr, (name, r.returncode, r.stdout, r.stderr)
            print(name, r.returncode, (r.stderr or r.stdout).strip(), flush=True)
            rows.append(dict(case=name, exit=r.returncode, stdout=r.stdout, stderr=r.stderr,
                             executable=hashlib.sha256((work/"test").read_bytes()).hexdigest(),
                             mutation=[filename, old, new], argv=list(map(str,cmd))))
            if filename:
                p.write_text(original)
    if output:
        output.write_text(json.dumps(rows,indent=2) + "\n")


if __name__ == "__main__":
    arg = argparse.ArgumentParser(description=__doc__)
    arg.add_argument("--record", type=Path)
    main(arg.parse_args().record)
