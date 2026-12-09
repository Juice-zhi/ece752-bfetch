"""Count vector result shapes using the encoded trace records, independently of the C++ reader."""
import argparse
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import struct


def inspect(path):
    zipped = path.read_bytes()
    buf = gzip.decompress(zipped)
    pos = 0
    result = Counter()
    shapes = Counter()
    while pos < len(buf):
        _, op = struct.unpack_from("<QB", buf, pos)
        pos += 9
        if op in (1, 2):
            _, width, base = struct.unpack_from("<QBB", buf, pos)
            pos += 10 + int(op == 2)
        elif op in (3, 4, 5, 9, 10, 11):
            taken = buf[pos]
            pos += 1 + 8*taken
        ni = buf[pos]
        inputs = set(buf[pos+1:pos+ni+1])
        pos += ni + 1
        no = buf[pos]
        outputs = buf[pos+1:pos+no+1]
        pos += no + 1
        contributing = []
        for r in outputs:
            vector = 32 <= r < 64
            words = 2 if vector else 1
            if vector:
                high = struct.unpack_from("<Q", buf, pos + 8)[0]
                result["nonzero_vector_high" if high else "zero_vector_high"] += 1
                if high and r in inputs:
                    result["nonzero_high_sharing_input_register"] += 1
            pos += words * 8
            if op == 1 and base and not vector and r in inputs:
                continue
            contributing.append(2 if vector and high else 1)
        result["records"] += 1
        if op != 1:
            continue
        pieces = sum(contributing)
        result["load_records"] += 1
        if width % pieces:
            result["historical_nondivisible_loads"] += 1
            result["historical_tail_bytes_lost"] += width % pieces
            shapes[str((width, tuple(contributing)))] += 1
    if pos != len(buf):
        raise ValueError("unconsumed or over-read trace")
    return dict(compressed_sha256=hashlib.sha256(zipped).hexdigest(), **result, tail_shapes=shapes)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("traces", nargs="+", type=Path)
    opts = p.parse_args()
    print(json.dumps({path.name: inspect(path) for path in opts.traces}, indent=2, sort_keys=True))
