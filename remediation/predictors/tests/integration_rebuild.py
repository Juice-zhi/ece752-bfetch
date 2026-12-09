"""Compare representative production and probe runs after the trace diagnostic change."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
import os
from pathlib import Path
import subprocess
import sys

from integration import ROOT, sha, write_json
from integration_verify import compare


def main(stage, output):
    production = stage / 'native'
    debug = stage / 'diagnostic'
    trace = stage / 'phased-rebuild.gz'
    subprocess.run([sys.executable, ROOT/'audit/predictors/loop_trace.py', trace, 'phased'], check=True)
    jobs = []
    env = os.environ.copy()
    env.pop('MALLOC_PERTURB_', None)
    for name, timing, mode, shadow in [('phased','perfect','oracle',0),('phased','perfect','oracle',1),
                                        ('fp','perfect','core',0),('int','real','oracle',0),('int','real','oracle',1),
                                        ('fp','perfect','off',0),('int','real','off',0)]:
        path = trace if name == 'phased' else ROOT/f'cbp2025/sample_traces/{name}/sample_{name}_trace.gz'
        args = (['-b'] if timing == 'perfect' else []) + ['-N']
        if mode != 'off':
            args += ['-B', mode, '-L', '32', '-K', f'brtc=4096,mht=2048,width=4,probe=64,shadow={shadow}']
        args.append(str(path))
        for sim in (production, debug):
            jobs.append(([name,timing,mode,shadow,32],sim,args,path))

    def execute(job):
        case, sim, args, path = job
        run = subprocess.run([sim,*args], env=env, text=True, capture_output=True, check=True)
        return dict(case=case, flavor=sim.name, trace_hash=sha(path), argv=[str(sim),*args],
                    exit=run.returncode, stdout=run.stdout, stderr=run.stderr)

    with ThreadPoolExecutor(max_workers=2) as pool:
        rows = list(pool.map(execute,jobs))
    write_json(output, dict(manifest=json.loads((stage/'manifest.json').read_text()), runs=rows))


def verify(path):
    data = json.loads(gzip.decompress((path/'final-rebuild.json.gz').read_bytes()))
    if len(data['runs']) != 14:
        raise ValueError('missing final rebuild runs')
    for flavor in ('native','diagnostic'):
        full = json.loads(gzip.decompress((path/f'candidate-{flavor}.json.gz').read_bytes()))
        old_src = full['manifest']['sources']
        new_src = data['manifest']['sources']
        changed = {key for key in old_src.keys() | new_src.keys() if old_src.get(key) != new_src.get(key)}
        allowed = {'lib/trace_reader.h', 'lib/core_lookahead.h', 'lib/ittage.h', 'Makefile', 'lib/Makefile'}
        if not changed <= allowed:
            raise ValueError(f'other production files differ between matrix and final rebuild: {changed}')
        reference = {tuple(r['case']):r for r in full['runs']}
        for row in (r for r in data['runs'] if r['flavor'] == flavor):
            base = reference[tuple(row['case'])]
            for key in ('stdout','stderr'):
                compare(base[key], row[key], f'rebuild {flavor}, {row["case"]} {key}')
    print('Final rebuild: 14 full reports (7 native, 7 diagnostic) and all event/seed/state samples match the matrix candidate.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    s = parser.add_subparsers(dest='action',required=True)
    c = s.add_parser('run')
    c.add_argument('stage', type=Path)
    c.add_argument('output', type=Path)
    s.add_parser('verify').add_argument('evidence', type=Path)
    args = parser.parse_args()
    if args.action == 'run':
        main(args.stage, args.output)
    else:
        verify(args.evidence)
