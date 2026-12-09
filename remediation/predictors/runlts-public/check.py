#!/usr/bin/env python3
"""Exercise a separately obtained, hash-pinned RUNLTS source with upstream CBP."""
import argparse
import gzip
import hashlib
import json
import os
import re
from pathlib import Path
import shlex
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
UPSTREAM = '607496629452740887dc1b90a46834cc90dda1e0'
FILES = {
    'my_cond_branch_predictor.cc': 'dd673059e19faa9d6902490e6a2d511aec51092ed1de9e0b7568080b2d0590d5',
    'my_cond_branch_predictor.h': '426c870ff54e8c80ca149a4ad3e49e96eecf4b38e1f938a9bb8c46ccf414c0be',
    'cond_branch_predictor_interface.cc': '05035f8ec4004d90374c7438da9f43c287e3a2753a428c5cee58ed4f53208d27',
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def replace_one(source, label, replacement):
    if source.count(label) != 1:
        raise ValueError(f'unexpected source at {label}')
    return source.replace(label, replacement)


def fields(source):
    # Minimal isolated experiment, restricted to the three read-before-write fields.
    for old, new in [('int NewlyDecay, NewlyUseful', 'int NewlyDecay = 0, NewlyUseful'),
                     ('uint64_t fphist;', 'uint64_t fphist = 0;'),
                     ('sCallStack::FeatureSize> C_hist;', 'sCallStack::FeatureSize> C_hist{};')]:
        source = replace_one(source, old, new)
    return source


def run(argv, **kwargs):
    return subprocess.run([str(x) for x in argv], check=True, **kwargs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path, help='three pinned submission files')
    parser.add_argument('upstream', type=Path, help='local ramisheikh/cbp2025 clone with pinned Git object')
    parser.add_argument('scratch', type=Path, help='new private build directory')
    parser.add_argument('--clang', help='Clang++ executable for a second compiler')
    parser.add_argument('--memcheck', action='store_true', help='run with VALGRIND and optional AUDIT_LOADER / AUDIT_LIBRARY_PATH')
    args = parser.parse_args()
    work = args.scratch.resolve()
    work.mkdir(parents=True)
    for name, expected in FILES.items():
        if digest((args.source / name).read_bytes()) != expected:
            raise ValueError(f'different public revision at {name}')
    kit = work / 'cbp'
    kit.mkdir()
    with (work / 'kit.tar').open('wb') as archive:
        run(['git', '-C', args.upstream, 'archive', UPSTREAM], stdout=archive)
    run(['tar', '-xf', work / 'kit.tar', '-C', kit])
    build_log = (work / 'build.log').open('w')
    run(['make', '-C', kit / 'lib', '-j1'], stdout=build_log, stderr=subprocess.STDOUT)
    audit = ROOT / 'audit/predictors'
    shim = work / 'fill.cc'
    # 0x3170 is the measured libstdc++ x86-64 make_shared allocation at this revision.
    shim.write_text(replace_one((audit / 'allocation_fill.cc').read_text(), 'size == 0x61a8', 'size == 0x3170'))
    run(['g++', '-shared', '-fPIC', '-std=c++17', '-O2', shim, '-o', work / 'fill.so'])
    trace = kit / 'sample_traces/fp/sample_fp_trace.gz'
    prefix = work / 'fp10k.gz'
    run(['python3', audit / 'trace_prefix.py', trace, '10000', prefix])
    records = {}
    def record(key, cmd, env=None, ok=(0,)):
        p = subprocess.run([str(a) for a in cmd], capture_output=True, env=os.environ | (env or {}))
        out, err = p.stdout.decode(), p.stderr.decode()
        records[key] = dict(command=shlex.join(map(str, cmd)), env=env or {}, status=p.returncode,
                            stdout=out, stderr=err, sha256=digest(p.stdout))
        (work / 'partial.json.gz').write_bytes(gzip.compress(json.dumps(records).encode(), compresslevel=1, mtime=0))
        if p.returncode not in ok:
            raise RuntimeError(f'{key}: {err[-500:]}')
        return out, err
    def fill(pattern):
        env = dict(LD_PRELOAD=str(work / 'fill.so'), AUDIT_FILL='1')
        if pattern in ('0', '1'):
            env['AUDIT_FILL'] = pattern
        else:
            # Relative to allocation, including its measured 16-byte control prefix.
            offset, length = {'decay':(17, 1), 'path':(9952, 8), 'stack':(12264, 64)}[pattern]
            env.update(AUDIT_OFFSET=str(offset), AUDIT_LENGTH=str(length))
        return env
    summary = {}
    for variant in ['stock', 'three_fields']:
        stage = work / variant
        stage.mkdir()
        for name in FILES:
            buf = (args.source / name).read_bytes()
            if variant == 'three_fields' and name.endswith('my_cond_branch_predictor.cc'):
                buf = fields(buf.decode()).encode()
            (stage / name).write_bytes(buf)
        for cc in filter(None, ['g++', args.clang]):
            for opt in ['-O0', '-O3']:
                tag = f'{variant}-{Path(cc).name}-{opt[1:]}'
                exe = work / tag
                run([cc, '-std=c++17', opt, '-g1', '-I', stage, HERE / 'transitions.cc', '-o', exe],
                    stdout=build_log, stderr=subprocess.STDOUT)
                for pattern in ['0', '1', 'decay', 'path', 'stack']:
                    first, second = [], []
                    for rep in range(2):
                        key = f'{tag}-{pattern}-{rep}'
                        out, err = record(key, [exe], fill(pattern))
                        if err.strip() != 'audit_filled_allocations=2':
                            raise AssertionError(f'{key}: setup allocation count {err!r}')
                        epochs = [[s.split(' ', 2)[2] for s in out.splitlines() if s.startswith(f'step {k} ')] for k in range(2)]
                        assert all(len(rows) == 512 for rows in epochs)
                        first.append(digest('\n'.join(epochs[0]).encode()))
                        second.append(digest('\n'.join(epochs[1]).encode()))
                    assert len(set(first)) == len(set(second)) == 1
                    summary[f'{tag}-{pattern}'] = [first[0], second[0]]
        cbp = stage / 'public-cbp'
        run(['g++', '-std=c++17', '-O3', '-g1', '-I', kit, stage / 'cond_branch_predictor_interface.cc',
             stage / 'my_cond_branch_predictor.cc', kit / 'lib/libcbp.a', '-lz', '-o', cbp],
            stdout=build_log, stderr=subprocess.STDOUT)
        if args.memcheck:
            loader = [os.environ['AUDIT_LOADER'], '--library-path', os.environ['AUDIT_LIBRARY_PATH']] if os.getenv('AUDIT_LOADER') else []
            for mode, tail in [('public-hooks', [work / f'{variant}-g++-O3']), ('upstream-fp10k', [cbp, prefix])]:
                _, diagnostic = record(f'memcheck-{variant}-{mode}', [os.getenv('VALGRIND', 'valgrind'), '--tool=memcheck',
                    '--num-callers=14', '--track-origins=yes', '--leak-check=no', *loader, *tail])
                errors = int(re.search(r'ERROR SUMMARY: ([0-9,]+) errors', diagnostic)[1].replace(',', ''))
                if mode == 'public-hooks':
                    assert (errors == 0) == (variant == 'three_fields'), (variant, errors)
                if variant == 'stock':
                    assert 'TAGE_do_allocation' in diagnostic and 'predict_using_given_hist' in diagnostic
        # Upstream -b skips the prediction/checkpoint but still delivers resolve.
        _, err = record(f'upstream-perfect-{variant}', [cbp, '-b', prefix], ok=(-6,))
        assert 'unordered_map::at' in err
        for workload, name, count, patterns in [(prefix, 'fp10k', 10000, ['0','1','decay','path','stack']),
                                                (trace, 'full-fp', 997741, ['0','1'])]:
            for pattern in patterns:
                key = f'{name}-{variant}-{pattern}'
                out, err = record(key, [cbp, workload], fill(pattern))
                assert err.strip() == 'audit_filled_allocations=1' and f'Read {count} instrs' in out, key
    # Every fresh cold-repair deterministic trace and every full FP report must agree under exact fills.
    for cc in filter(None, ['g++', args.clang]):
        for opt in ['O0', 'O3']:
            prefix_key = f'three_fields-{Path(cc).name}-{opt}-'
            vals = {v[0] for k,v in summary.items() if k.startswith(prefix_key)}
            assert len(vals) == 1, prefix_key
    assert len({v[0] for k,v in summary.items() if k.startswith('three_fields-')}) == 1
    assert len({v[0] for k,v in summary.items() if k.startswith('stock-g++-O3-')}) > 1
    assert summary['three_fields-g++-O3-0'][0] != summary['three_fields-g++-O3-0'][1], 'warm-reset witness disappeared'
    for workload in ['full-fp', 'fp10k']:
        hashes = [v['sha256'] for k,v in records.items() if k.startswith(f'{workload}-three_fields-')]
        assert len(set(hashes)) == 1, workload
    assert records['full-fp-stock-0']['sha256'] != records['full-fp-stock-1']['sha256']
    assert records['fp10k-stock-decay']['sha256'] == records['fp10k-stock-1']['sha256']
    records['transition_sha256'] = summary
    for cc in filter(None, ['g++', args.clang]):
        record(f'version-{Path(cc).name}', [cc, '--version'])
    records['binary_sha256'] = {p.name if p.parent == work else str(p.relative_to(work)): digest(p.read_bytes())
        for p in sorted(work.rglob('*')) if p.is_file() and (p.name == 'public-cbp' or p.name.endswith(('-O3', '-O0')))}
    with (work / 'records.json.gz').open('wb') as raw:
        raw.write(gzip.compress(json.dumps(records, sort_keys=True).encode(), mtime=0))
    print(f'{len(records)} records verified in {work}/records.json.gz')

if __name__ == '__main__':
    main()
