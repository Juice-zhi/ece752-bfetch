"""Probe full-report and state-stream repeatability in fresh, heap-perturbed processes."""
import argparse
import os
from pathlib import Path
import subprocess
import sys

from integration import ROOT, sha, write_json
from integration_verify import compare


def except_cycwp(row):
    return ''.join(line for line in row['stdout'].splitlines(True)
                   if line.partition('=')[0].rstrip() != 'CycWP')


def main(stage, scratch, output):
    scratch.mkdir(parents=True, exist_ok=False)
    trace = scratch / 'fp10k.gz'
    subprocess.run([sys.executable,ROOT/'audit/predictors/trace_prefix.py',
                    ROOT/'cbp2025/sample_traces/fp/sample_fp_trace.gz','10000',trace], check=True)
    sim = stage/'diagnostic'
    flags = ['-b','-N','-B','core','-K','brtc=4096,mht=2048,width=4,probe=64',str(trace)]
    data = []
    for fill in [0, 85, 170]:
        pair = []
        for repeat in (1,2):
            env = dict(os.environ, MALLOC_PERTURB_=str(fill))
            run = subprocess.run([sim, *flags], env=env, text=True, capture_output=True, check=True)
            rec = dict(fill=fill, repeat=repeat, stdout=run.stdout, stderr=run.stderr, exit=run.returncode)
            data.append(rec)
            pair.append(rec)
        compare(pair[0]['stdout'], pair[1]['stdout'], f'full report, same fill {fill}')
        compare(pair[0]['stderr'], pair[1]['stderr'], f'state, same fill {fill}')
    # Record the complete reports before checking cross-fill invariants.
    write_json(output,dict(runs=data,trace_hash=sha(trace),binary_hash=sha(sim),argv=[str(sim),*flags]))
    for rec in data:
        compare(rec['stderr'], data[0]['stderr'], 'architecture changed with heap fill')
        compare(except_cycwp(rec), except_cycwp(data[0]), 'report changed outside known aggregate CycWP')
        print(rec['fill'], rec['repeat'], next(l for l in rec['stdout'].splitlines() if l.partition('=')[0].rstrip() == 'CycWP'),
              rec['stderr'].splitlines()[-2])


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ['stage','scratch','output']:
        p.add_argument(name, type=Path)
    args = p.parse_args()
    main(args.stage, args.scratch, args.output)
