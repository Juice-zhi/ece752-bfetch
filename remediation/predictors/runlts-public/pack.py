#!/usr/bin/env python3
"""Store each distinct byte-exact UTF-8 output once and validate stream references."""
import gzip
import hashlib
import json
from pathlib import Path
import sys


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def pack(source, dest):
    records = json.loads(gzip.decompress(Path(source).read_bytes()))
    streams = {}
    for row in records.values():
        if 'stdout' not in row:
            continue
        assert sha(row['stdout']) == row['sha256']
        for name in ['stdout', 'stderr']:
            value = row.pop(name)
            key = sha(value)
            streams[key] = value
            row[name + '_sha256'] = key
    data = dict(streams=streams, records=records)
    Path(dest).write_bytes(gzip.compress(json.dumps(data, sort_keys=True).encode(), mtime=0))


if __name__ == '__main__':
    pack(*sys.argv[1:])
