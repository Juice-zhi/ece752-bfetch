"""Build the synthetic retry fixture and verify the public simulator counters."""
import argparse
import gzip
import hashlib
import json
import platform
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Selected exact event counts, in the order induced by each fixture.
EXPECTED = {
    "lifecycle": {
        "issued": 4, "useful": 2, "unused evictions": 2,
        "score increases": 2, "score decreases": 1, "blocked to allowed": 2,
        "allowed to blocked": 1, "recovered PCs": 1, "recovered PCs later allowed": 1,
    },
    "disabled": {"blocked candidates": 128, "opportunities": 0, "eligible": 0, "issued": 0},
    "duplicate": {"opportunities": 6, "eligible": 2, "recent duplicates": 1, "issued": 1},
    "replaced": {"L1 redundant": 1, "memory requests": 1},
    "saturated": {"useful": 1, "score increases": 0, "blocked to allowed": 0},
    "zero_pc": {"issued": 1, "useful": 1, "score increases": 1, "blocked to allowed": 1},
    "memory_probe": {"memory requests": 2, "memory wait cycles": 10},
    "memory_ordinary": {"memory requests": 0, "memory wait cycles": 0},
    "pressure": {
        "opportunities": 103, "eligible": 103, "queue duplicates": 1, "queue full": 1,
        "queued": 101, "LDST putbacks": 1, "expired": 1, "issued": 100,
    },
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, help="write a new gzipped JSON run record")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="bfetch-retry-test-") as directory:
        binary = Path(directory) / "retry"
        lib = Path("cbp2025/lib")
        command = ["g++", "-std=c++17", "-O2", "-I", str(lib), "tests/retry.cc",
                   lib / "cache.cc", lib / "parameters.cc", lib / "resource_schedule.cc",
                   "-o", binary]
        command = list(map(str, command))
        subprocess.run(command, cwd=ROOT, check=True)
        digest = hashlib.sha256(binary.read_bytes()).hexdigest()
        first = subprocess.check_output([binary], text=True)
        second = subprocess.check_output([binary], text=True)
    if first != second:
        raise SystemExit("Synthetic runs differed")
    results = {}
    for line in first.splitlines():
        if line.startswith("CASE "):
            case = line.removeprefix("CASE ")
            results[case] = {}
        elif line.startswith("Retry "):
            key, count = line.removeprefix("Retry ").rsplit(" :", 1)
            results[case][key] = int(count)
    for case, counters in EXPECTED.items():
        for key, expected in counters.items():
            observed = results[case][key]
            if observed != expected:
                raise SystemExit(f"{case}: {key}={observed}, expected {expected}")
        print("PASS", case, {key: results[case][key] for key in counters})
    print(first.splitlines()[-1])
    print("PASS two fresh processes produced identical reports")
    if args.evidence:
        def capture(*cmd):
            return subprocess.check_output(cmd, text=True, cwd=ROOT).strip()
        inputs = ["tests/retry.cc", "tests/check_retry.py", *(
            str(lib / name) for name in ("bfetch.h", "cache.cc", "cache.h", "stride_prefetcher.h",
                                         "parameters.cc", "resource_schedule.cc", "resource_schedule.h")
        )]
        record = dict(head=capture("git", "rev-parse", "HEAD"), status=capture("git", "status", "--short"),
                      source_sha256={p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in inputs},
                      compiler=capture("g++", "--version").splitlines()[0], host=platform.platform(),
                      cwd=str(ROOT), build=command, binary_sha256=digest, argv=[str(binary)],
                      runs=2, exit_codes=[0, 0], identical_stdout=True, stdout=first)
        with args.evidence.open("xb") as out:
            out.write(gzip.compress(json.dumps(record, indent=2).encode(), mtime=0))


if __name__ == "__main__":
    main()
