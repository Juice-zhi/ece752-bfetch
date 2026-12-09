"""Clean build and run a bounded predictor correctness matrix. Run from any directory."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
BASE = '0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path, data):
    path.write_bytes(gzip.compress(json.dumps(data, sort_keys=True).encode(), mtime=0))


def replace(path, source, target):
    original = path.read_text()
    if original.count(source) != 1:
        raise ValueError(f"expected one occurrence of {source!r} in {path}")
    path.write_text(original.replace(source, target))


def build(label, tmp):
    stage = tmp / label
    stage.mkdir(parents=True, exist_ok=False)
    archive = stage / 'tree.tar'
    subprocess.run(['git', 'archive', '-o', archive, BASE, 'cbp2025'], cwd=ROOT, check=True)
    subprocess.run(['tar', 'xf', archive], cwd=stage, check=True)
    archive.unlink()
    cbp = stage / 'cbp2025'
    if label == 'candidate':
        # Exclude objects, binaries and unrelated untracked files from the build.
        dirs = ['cbp2025', 'cbp2025/lib']
        paths = subprocess.check_output(['git', 'ls-files', '-co', '--exclude-standard', '--', *dirs], cwd=ROOT, text=True)
        for name in paths.splitlines():
            path = ROOT / name
            if path.is_file() and (path.suffix in ('.cc', '.h') or path.name == 'Makefile'):
                shutil.copy2(path, stage / name)
    info = dict(base=BASE, compiler=subprocess.check_output(['g++','--version'], text=True),
                sources={str(p.relative_to(cbp)): sha(p) for p in sorted(cbp.rglob('*'))
                         if p.suffix in ('.cc','.h') or p.name == 'Makefile'})
    with (stage / 'build.log').open('w') as log:
        subprocess.run(['make', '-j2', 'cbp'], cwd=cbp, stdout=log, stderr=subprocess.STDOUT, check=True)
        shutil.copy2(cbp / 'cbp', stage / 'native')
        adapter = cbp / 'cond_branch_predictor_interface.cc'
        extra = '#define TRACE_BASELINE\n' if label == 'base' else '#include "tage_digest.h"\n'
        replace(adapter, '#include <cassert>', '#include <cassert>\n' + extra + '#include "integration_probe.h"')
        replace(adapter, '    return my_prediction;', """    probe::event('P',seq_no,piece,pc,my_prediction,pred_cycle,0);
    return my_prediction;""")
        end = 'cbp2016_tage_sc_l.TrackOtherInst(pc, br_type, pred_dir, resolve_dir, next_pc);\n    }'
        replace(adapter, end, end + "\n    probe::event('H',seq_no,piece,pc,(br_type << 2) | (pred_dir << 1) | resolve_dir,next_pc,0);")
        end = 'cond_predictor_impl.update(seq_no, piece, pc, _resolve_dir, pred_dir, _next_pc);'
        replace(adapter, end, end + "\n            probe::event('U',seq_no,piece,pc,(pred_dir << 1) | _resolve_dir,_next_pc,execute_cycle);")
        replace(adapter, 'cbp2016_tage_sc_l.terminate();', 'probe::finish();\n    cbp2016_tage_sc_l.terminate();')
        uarch = cbp / 'lib/uarchsim.cc'
        line = 'bfetch.on_branch_decode(*brecs, predict_cycle + DQ_LATENCY);'
        replace(uarch, line, """extern void integration_probe_decode(bool,uint64_t,uint64_t,uint64_t);
      integration_probe_decode(true,seq_no,inst->pc,predict_cycle + DQ_LATENCY);
      """ + line + """
      integration_probe_decode(false,seq_no,inst->pc,predict_cycle + DQ_LATENCY);""")
        for name in (['integration_probe.h'] if label == 'base' else ['integration_probe.h','tage_digest.h']):
            shutil.copy2(HERE / name, cbp / name)
            info.setdefault('probe_headers', {})[name] = sha(HERE / name)
        (cbp / 'cbp').unlink()  # Library is an order-only make dependency.
        subprocess.run(['make', '-j2', 'cbp'], cwd=cbp, stdout=log, stderr=subprocess.STDOUT, check=True)
        shutil.copy2(cbp / 'cbp', stage / 'diagnostic')
    info['binaries'] = {name:sha(stage/name) for name in ('native','diagnostic')}
    (stage/'manifest.json').write_text(json.dumps(info, indent=2))


def cases():
    # Baseline/observation/effect controls on both entire bundled traces.
    for trace in ('fp', 'int', 'phased'):
        for timing in ('perfect', 'real'):
            for mode, shadow in [('off', 0), ('tournament', 0), ('core', 0), ('oracle',0), ('oracle',1), ('oracle',2)]:
                yield trace, timing, mode, shadow, 32
    for depth in (1,8):
        for shadow in (0,1,2):
            yield 'phased', 'perfect', 'oracle', shadow, depth


def collect(label, tmp, flavor, dest):
    stage = tmp / label
    sim = stage / flavor
    gen = tmp / 'phased.gz'
    subprocess.run([sys.executable, ROOT/'audit/predictors/loop_trace.py', gen, 'phased'], check=True)
    output = []
    for trace, timing, mode, shadow, depth in cases():
        path = gen if trace == 'phased' else ROOT/f'cbp2025/sample_traces/{trace}/sample_{trace}_trace.gz'
        args = ['-b'] if timing == 'perfect' else []
        args.append('-N')  # no stride requests
        if mode != 'off':
            args += ['-B', mode, '-L', str(depth), '-K', f'brtc=4096,mht=2048,width=4,probe=64,shadow={shadow}']
        # Deliberately avoid heap-fill workarounds. Keep any observable report differences.
        env = os.environ.copy()
        env.pop('MALLOC_PERTURB_', None)
        run = subprocess.run([sim,*args,path], text=True, capture_output=True, env=env)
        datum = dict(case=[trace,timing,mode,shadow,depth], argv=[str(sim), *args, str(path)],
                     trace_hash=sha(path), exit=run.returncode, stdout=run.stdout, stderr=run.stderr)
        output.append(datum)
        if run.returncode or run.stdout.splitlines().count('EOF') != 1:
            write_json(dest, output)
            raise RuntimeError(f'incomplete run {datum["argv"]}: {run.stderr}')
    write_json(dest, dict(manifest=json.loads((stage/'manifest.json').read_text()), flavor=flavor, runs=output))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=['build','native','diagnostic'])
    parser.add_argument('variant', choices=['base','candidate'])
    parser.add_argument('scratch', type=Path)
    parser.add_argument('output', nargs='?', type=Path)
    args = parser.parse_args()
    if args.stage == 'build':
        build(args.variant, args.scratch.resolve())
    else:
        if args.output is None:
            parser.error('collection needs an output .json.gz')
        collect(args.variant, args.scratch.resolve(), args.stage, args.output)
