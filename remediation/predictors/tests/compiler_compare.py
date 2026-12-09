"""Compare six final native oracle runs from a second compiler to the saved GCC reports."""
import argparse
import gzip
import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path

from integration import ROOT, sha, write_json
from integration_verify import common_report


def run_check(exe, reference, dest):
    with gzip.open(reference, 'rt') as saved:
        gcc = {tuple(r['case']): r for r in json.load(saved)['runs']}
    rows = []
    env = os.environ.copy()
    env.pop('MALLOC_PERTURB_', None)
    with tempfile.TemporaryDirectory() as tmp:
        loop = Path(tmp)/'phased.gz'
        subprocess.run(['python3', ROOT/'audit/predictors/loop_trace.py', loop, 'phased'], check=True)
        for trace, timing in [('phased','perfect'), ('fp','real'), ('int','real')]:
            common = []
            trace_path = loop if trace == 'phased' else ROOT/f'cbp2025/sample_traces/{trace}/sample_{trace}_trace.gz'
            for shadow in (0, 1):
                key = (trace,timing,'oracle',shadow,32)
                peer = gcc[key]
                args = peer['argv'].copy()
                args[0], args[-1] = str(exe), str(trace_path)
                p = subprocess.run(args, text=True, capture_output=True, env=env, check=True)
                row = dict(case=key, stdout=p.stdout, stderr=p.stderr, argv=args,
                           exit=p.returncode, trace_sha256=sha(trace_path),
                           gcc_stdout_sha256=hashlib.sha256(peer['stdout'].encode()).hexdigest())
                rows.append(row)
                print(key, 'GCC and Clang complete stdout equal', p.stdout == peer['stdout'])
                common.append(common_report(row))
            assert common[0] == common[1], 'observation changed reported architectural behavior'
    write_json(dest, dict(clang_elf_sha256=sha(exe), runs=rows))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('binary', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    run_check(args.binary.resolve(), ROOT/'remediation/predictors/evidence/integration/candidate-native.json.gz', args.output)
