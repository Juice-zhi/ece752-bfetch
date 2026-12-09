"""Compare a clean binary with the isolated invalid-first LRU diagnostic on bundled INT."""
import argparse
from pathlib import Path
import gzip
import hashlib
import json
import re
import subprocess

ROOT = Path(__file__).resolve().parents[2]
TRACE = "cbp2025/sample_traces/int/sample_int_trace.gz"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("clean", type=Path)
    parser.add_argument("modified", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    args.out.mkdir(parents=True)
    manifest = {"checkpoint":"2e66acc75fe64261ed25cd164c0432658b31a84f",
                "trace_sha256": digest(ROOT / TRACE),
                "patch_sha256": digest(Path(__file__).parent / "invalid-first.patch"),
                "compiler": subprocess.check_output(["g++","--version"], text=True).splitlines()[0],
                "runs": []}
    for period, lru in [(64, 0), (0, 1), (64, 1)]:
        argv = ["-b", "-N", "-B", "core", "-K", f"brtc=4096,mht=2048,width=4,probe={period},l1pflru={lru}", TRACE]
        controls = []
        for label, binary in (("clean",args.clean), ("invalid-first",args.modified)):
            binary = binary.resolve()
            run = subprocess.run([binary, *argv], cwd=ROOT, capture_output=True, check=True)
            assert not run.stderr and b"instructions = 997301\n" in run.stdout
            name = f"{label}-N{period}-lru{lru}"
            with (args.out / f"{name}.stdout.gz").open("xb") as f:
                f.write(gzip.compress(run.stdout, mtime=0))
            row = {"name":name, "exit_code":0, "argv":argv, "binary_sha256":digest(binary),
                   "stdout_sha256":hashlib.sha256(run.stdout).hexdigest()}
            for k, p in (("cycles",r"^cycles\s+= (\d+)"),
                         ("all_bfetch_issues",r"^Prefetches issued :(\d+)"),
                         ("probe_issues",r"^Retry issued :(\d+)"),
                         ("useful",r"^Retry useful :(\d+)"),
                         ("unused",r"^Retry unused evictions :(\d+)"),
                         ("recovered_pcs",r"^Retry recovered PCs :(\d+)")):
                row[k] = int(re.search(p, run.stdout.decode(), re.M).group(1))
            manifest["runs"].append(row)
            controls.append(run.stdout)
            print(name, row["cycles"], row["useful"], row["unused"], flush=True)
        if not lru:
            assert controls[0] == controls[1], "Default MRU control changed"
    (args.out / "replacement.json").write_text(json.dumps(manifest, indent=2) + "\n")


if __name__ == "__main__":
    main()
