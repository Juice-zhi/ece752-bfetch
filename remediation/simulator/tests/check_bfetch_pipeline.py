#!/usr/bin/env python3
"""Run the staged B-Fetch calendar and independent reset/cancellation mutations."""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[3]
LIB = ROOT / "cbp2025/lib"
TEST = Path(__file__).with_name("bfetch_pipeline.cc")

# Each mutant should stop at the targeted behavioral assertion. A compile failure
# or unrelated crash cannot kill a mutant for the purpose of this experiment.
MUTANTS = {
    "score-younger-state": (
        "sample.direction.chosen == b.taken;",
        "tournament.predict(ghist, tournament.local_history(b.pc)) == b.taken;",
        "bf.stat_tournament_cond == 2 && bf.stat_tournament_correct == 0"),
    "admit-during-lookup": (
        "candidates.push_back({lookup_cycle + 1, block, pc, truth, unknown});",
        "candidate(block, pc, lookup_cycle + 1, truth.get(), unknown);",
        "bf.stat_candidates == 0 && bf.candidates.size() == 1"),
    "erase-pc-zero": (
        "// Cache ownership is typed.",
        "if (load_pc == 0) return; // Cache ownership is typed.",
        "bf.issue(p, 12)"),
    "retain-canceled-duplicate": (
        "if (slot == p.address) slot.reset();",
        "(void)slot;",
        "bf.issue(p, 47)"),
    "walk-past-width": (
        "lane < la_width && w.depth < depth_limit", "w.depth < depth_limit",
        "walk(false, false, 1) == expected"),
}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--mutations", action="store_true")
    args = ap.parse_args()
    env = dict(os.environ, LC_ALL="C", ASAN_OPTIONS="detect_leaks=1",
               UBSAN_OPTIONS="print_stacktrace=1:halt_on_error=1")
    cxx = os.environ.get("CXX", "g++")
    print(subprocess.check_output([cxx, "--version"], text=True).splitlines()[0], flush=True)
    print("Seeded calendar covers 179544 cycles, finite age, cancellation and FIFO issue", flush=True)
    header = (LIB / "bfetch.h").read_text()
    for path in [LIB / "bfetch.h", LIB / "stride_prefetcher.h", TEST]:
        print(path.name + " sha256=" + hashlib.sha256(path.read_bytes()).hexdigest(), flush=True)
    print("flags: -std=c++17 -O0 -g0 -fno-access-control; clean run adds "
          "-fsanitize=address,undefined -fno-sanitize-recover=all", flush=True)
    with tempfile.TemporaryDirectory(prefix="bfetch-stages-") as tmp:
        work = Path(tmp)
        # For a mutant, the header included by the test translation unit resolves
        # to this disposable copy; all other source comes from the same checkout.
        binary = work / "stages"
        command = [cxx, "-std=c++17", "-O0", "-g0", "-fno-access-control",
                   "-I", str(work), "-I", str(LIB), str(TEST), "-o", str(binary)]
        subprocess.run(command + ["-fsanitize=address,undefined", "-fno-sanitize-recover=all"],
                       check=True, env=env)
        subprocess.run([binary], check=True, env=env)
        if args.mutations:
            for name, (old, new, message) in MUTANTS.items():
                assert header.count(old) == 1, name
                (work / "bfetch.h").write_text(header.replace(old, new))
                subprocess.run(command, check=True, env=env)
                run = subprocess.run([binary], text=True, capture_output=True, env=env)
                if run.returncode != 1 or message not in run.stderr:
                    raise RuntimeError(f"{name} returned {run.returncode}: {run.stderr}")
                print(f"detected {name}: {run.stderr.strip()}", flush=True)


if __name__ == "__main__":
    main()
