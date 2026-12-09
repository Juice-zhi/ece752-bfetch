"""Place a real branch dependent on the last result of an A64 ADD chain."""
import argparse
import gzip
from pathlib import Path
import struct
import subprocess

from chains import serialize

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("binary", type=Path)
    p.add_argument("output", type=Path)
    a = p.parse_args()
    a.output.mkdir(parents=True, exist_ok=True)
    for count, taken in ((31, False), (31, True), (32, False), (32, True)):
        # x1 is 5 throughout. Taken corresponds to CBNZ x1, +8, untaken
        # to CBZ x1, +8. Both read the previously written x1, no flag input.
        records = serialize(0, (65, 1), 5)
        prefix = records[:len(records) * count // 32]
        pc = 0x1000 + 4 * count
        branch = struct.pack("<QBB", pc, 3, taken)
        if taken:
            branch += struct.pack("<Q", pc + 8)
        branch += bytes([1, 1, 0])
        tail = struct.pack("<QBBBBBQ", pc + (8 if taken else 4), 0, 1, 1, 1, 1, 5)
        trace = a.output / f"after_{count}_taken_{int(taken)}.gz"
        trace.write_bytes(gzip.compress(prefix + branch + tail, mtime=0))
        run = subprocess.run([a.binary.resolve(), trace], capture_output=True, check=True)
        (a.output / f"after_{count}_taken_{int(taken)}.stdout").write_bytes(run.stdout)
        (a.output / f"after_{count}_taken_{int(taken)}.stderr").write_bytes(run.stderr)
        lines = run.stdout.decode().splitlines()
        half_header = next(i for i,line in enumerate(lines) if "(50 Perc instructions)" in line)
        print(count, taken, lines[half_header+1].strip())
        print(count, taken, lines[half_header+2].strip())

if __name__ == "__main__":
    main()
