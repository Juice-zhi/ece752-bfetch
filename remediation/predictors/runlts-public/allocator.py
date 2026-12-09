#!/usr/bin/env python3
"""Replay the predictor-only test under two actual malloc implementations."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import subprocess


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('results', type=Path, help='scratch output of check.py')
    parser.add_argument('jemalloc', type=Path, help='installed libjemalloc.so')
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    jemalloc = str(args.jemalloc.resolve())
    common = {k: v for k, v in os.environ.items()
              if k not in {'LD_PRELOAD', 'MALLOC_PERTURB_', 'MALLOC_CONF'}}
    modes = {'glibc': {}, 'glibc-85': {'MALLOC_PERTURB_': '85'},
             'glibc-170': {'MALLOC_PERTURB_': '170'}, 'jemalloc': {'LD_PRELOAD': jemalloc},
             'jemalloc-zero': {'LD_PRELOAD': jemalloc, 'MALLOC_CONF': 'zero:true'},
             'jemalloc-junk': {'LD_PRELOAD': jemalloc, 'MALLOC_CONF': 'junk:true'}}
    streams = {}
    records = []
    by_variant = {}
    for variant in ['stock', 'three_fields']:
        hashes = set()
        exe = args.results / (variant + '-g++-O3')
        for mode, env in modes.items():
            for rep in [1, 2]:
                run = subprocess.run([exe], capture_output=True, env=common | env, check=True)
                for data in [run.stdout, run.stderr]:
                    streams[sha(data)] = data.decode()
                rows = [line for line in run.stdout.splitlines() if line.startswith(b'step 0 ')]
                assert len(rows) == 512
                cold = sha(b'\n'.join(rows))
                hashes.add(cold)
                records.append(dict(mode=mode, variant=variant, repeat=rep, environment=env,
                                    exit=run.returncode, binary_sha256=sha(exe.read_bytes()),
                                    stdout=sha(run.stdout), stderr=sha(run.stderr), cold=cold))
        by_variant[variant] = len(hashes)
    data = dict(records=records, streams=streams, jemalloc_sha256=sha(args.jemalloc.read_bytes()),
                distinct_cold_streams=by_variant)
    args.output.write_bytes(gzip.compress(json.dumps(data, sort_keys=True).encode(), mtime=0))
    assert by_variant['three_fields'] == 1, by_variant
    print(by_variant)


if __name__ == '__main__':
    main()
