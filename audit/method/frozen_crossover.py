"""Repeat a small binary-by-period cross-check on the two bundled traces. Run from repo root."""
import argparse
import csv
import gzip
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("raw", type=Path, help="new .jsonl.gz file for per-invocation output")
    args = parser.parse_args()
    columns = ("elf", "sample", "period", "shadow", "instructions", "cycles", "ipc", "issues", "cond_misp")
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(columns)
    records = []
    for sample in ("int", "fp"):
        trace = f"cbp2025/sample_traces/{sample}/sample_{sample}_trace.gz"
        for elf, shadow in (("v2", 0), ("v5", 0), ("v5", 1)):
            for period in (0, 64):
                binary = f"bin/cbp_{elf}"
                knobs = f"brtc=4096,mht=2048,width=4,probe={period}" + (",shadow=1" if shadow else "")
                argv = [binary, "-b", "-N", "-B", "oracle", "-K", knobs, trace]
                result = subprocess.run(argv, text=True, capture_output=True, check=True)
                records.append(dict(argv=argv, binary_sha256=digest(binary), trace_sha256=digest(trace),
                                    returncode=result.returncode, stdout=result.stdout, stderr=result.stderr))
                values = [re.search(pattern, result.stdout, re.M)[1] for pattern in (
                    r"^instructions = (\d+)$", r"^cycles\s+= (\d+)$", r"^IPC\s+= ([\d.]+)$",
                    r"^Prefetches issued :(\d+)$", r"^CondDirect\s+\d+\s+(\d+)")]
                assert f"BFETCH_PROBE_PERIOD = {period}\n" in result.stdout
                assert "EOF" in result.stdout.splitlines() + result.stderr.splitlines() and f"Read {values[0]} instrs" in result.stdout + result.stderr
                writer.writerow([elf, sample, period, shadow, *values])
                sys.stdout.flush()
    with args.raw.open("xb") as out:
        data = "".join(json.dumps(r, separators=(",", ":")) + "\n" for r in records)
        out.write(gzip.compress(data.encode(), mtime=0))

if __name__ == "__main__":
    main()
