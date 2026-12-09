"""Width-at-issue oracle for source-free ALUs in one fetch bundle."""
import argparse
import gzip
import hashlib
from pathlib import Path
import re
import struct
import subprocess
import tempfile


def metric(stdout, name):
    values = re.findall(r"^" + name + r"\s*=\s*(\d+)$", stdout, re.MULTILINE)
    if len(values) != 1:
        raise ValueError((name, values))
    return int(values[0])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("--checkpoint", action="store_true")
    args = parser.parse_args()
    binary = args.binary.resolve()
    print("elf_sha256", hashlib.sha256(binary.read_bytes()).hexdigest())
    failures = set()
    with tempfile.TemporaryDirectory() as tmp:
        trace = Path(tmp) / "alu.gz"
        for count in (17, 771):
            payload = b"".join(struct.pack("<QBBBBQ", 0x1000 + 4*i, 0, 0, 1, 1, 0)
                               for i in range(count))
            trace.write_bytes(gzip.compress(payload, mtime=0))
            print("trace_sha256", count, hashlib.sha256(trace.read_bytes()).hexdigest())
            for width in (1, 3, 8, 16):
                # WINDOW=1024 fits the bundle. No inputs, one-cycle execute latency.
                # Issuing all N takes ceil(N/W) cycles starting at fill cycle 10.
                expected = 10 + (count + width - 1) // width
                argv = [binary, "-N", "-b", "-F", "0,0,0,0,0",
                        "-A", str(width), trace]
                run = subprocess.run(argv, text=True, capture_output=True, check=True)
                if metric(run.stdout, "instructions") != count:
                    raise ValueError("unexpected instruction count")
                actual = metric(run.stdout, "cycles")
                print("count", count, "width", width, "expected", expected, "actual", actual)
                if expected != actual:
                    failures.add((count, width))
    wanted = {(771, 1)} if args.checkpoint else set()
    if failures != wanted:
        raise ValueError(f"expected failures {wanted}, observed {failures}")


if __name__ == "__main__":
    main()
