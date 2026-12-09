"""Copy the first N complete encoded instructions of a bundled CBP trace to a gzip file."""
import argparse
import gzip
from pathlib import Path

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace", type=Path)
    parser.add_argument("count", type=int)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    data = gzip.decompress(args.trace.read_bytes())
    pos = 0
    for _ in range(args.count):
        kind = data[pos + 8]
        pos += 9
        if kind in (1, 2):
            pos += 10 + (kind == 2)
        if kind in (3, 4, 5, 9, 10, 11):
            pos += 1 + 8 * data[pos]
        pos += 1 + data[pos]
        nout = data[pos]
        regs = data[pos + 1:pos + 1 + nout]
        pos += 1 + nout + sum(16 if 32 <= reg < 64 else 8 for reg in regs)
    if pos > len(data):
        raise ValueError("requested prefix exceeds trace")
    args.output.write_bytes(gzip.compress(data[:pos], mtime=0))

if __name__ == "__main__":
    main()
