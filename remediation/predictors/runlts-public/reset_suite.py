#!/usr/bin/env python3
"""Build and verify the public-source reset candidate against the preceding cold controls."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import subprocess

from reset_candidate import create


def sha(buf):
    return hashlib.sha256(buf).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path, help='unmodified public source')
    parser.add_argument('cold_results', type=Path, help='scratch from check.py')
    parser.add_argument('new_scratch', type=Path)
    parser.add_argument('--jemalloc', type=Path, required=True)
    parser.add_argument('--clang', required=True)
    parser.add_argument('--memcheck', action='store_true')
    args = parser.parse_args()
    work = args.new_scratch.resolve()
    stage = work / 'candidate'
    create(args.source, stage)
    cold = args.cold_results.resolve()
    control = json.loads(gzip.decompress((cold / 'records.json.gz').read_bytes()))
    expected = control['transition_sha256']['three_fields-g++-O3-0'][0]
    fixture = Path(__file__).with_name('reset.cc').resolve()
    records, streams = {}, {}
    env = {k:v for k,v in os.environ.items() if k not in ('LD_PRELOAD','MALLOC_PERTURB_','MALLOC_CONF')}

    def record(label, argv, extra=None):
        argsv = [str(x) for x in argv]
        p = subprocess.run(argsv, capture_output=True, env=env | (extra or {}))
        for data in (p.stdout, p.stderr):
            streams[sha(data)] = data.decode()
        records[label] = dict(command=shlex.join(argsv), env=extra or {}, status=p.returncode,
                              stdout=sha(p.stdout), stderr=sha(p.stderr))
        if p.returncode:
            raise RuntimeError(f'{label}: exit {p.returncode}: {p.stderr.decode()[-1200:]}')
        return p.stdout.decode(), p.stderr.decode()

    def verify(out):
        rows = [line[4:] for line in out.splitlines() if line.startswith('row ')]
        assert len(rows) == 1024 and rows[:512] == rows[512:]
        assert sha('\n'.join(rows[:512]).encode()) == expected
        end = [line for line in out.splitlines() if line.startswith('PASS ')]
        assert len(end) == 1
        return end[0]

    summaries = set()
    jem = {'LD_PRELOAD': str(args.jemalloc.resolve())}
    modes = {'glibc':{}, 'glibc-85':{'MALLOC_PERTURB_':'85'}, 'glibc-170':{'MALLOC_PERTURB_':'170'},
             'jemalloc':jem, 'jemalloc-zero':jem | {'MALLOC_CONF':'zero:true'},
             'jemalloc-junk':jem | {'MALLOC_CONF':'junk:true'}}
    for cc in ['g++', args.clang]:
        for opt in ['-O0', '-O3']:
            tag = f'{Path(cc).name}-{opt[1:]}'
            binary = work / tag
            record('build-' + tag, [cc, '-std=c++17', opt, '-g1', '-I', stage, fixture, '-o', binary])
            for mode, options in modes.items():
                for rep in [0, 1]:
                    stdout, _ = record(f'{tag}-{mode}-{rep}', [binary], options)
                    summaries.add(verify(stdout))
    assert len(summaries) == 1
    binary = work / 'asan'
    record('build-sanitizer', ['g++', '-std=c++17', '-O1', '-g1', '-fno-omit-frame-pointer',
           '-fsanitize=address,undefined', '-fno-sanitize-recover=all', '-I', stage, fixture, '-o', binary])
    stdout, stderr = record('asan-ubsan-lsan', [binary], {'ASAN_OPTIONS':'detect_leaks=1', 'UBSAN_OPTIONS':'print_stacktrace=1'})
    assert verify(stdout) in summaries and stderr == ''
    if args.memcheck:
        loader = [os.environ['AUDIT_LOADER'], '--library-path', os.environ['AUDIT_LIBRARY_PATH']] if os.getenv('AUDIT_LOADER') else []
        stdout, stderr = record('memcheck-leaks', [os.getenv('VALGRIND', 'valgrind'), '--tool=memcheck',
             '--track-origins=yes', '--leak-check=full', '--show-leak-kinds=all',
             '--errors-for-leak-kinds=definite,indirect,possible', '--error-exitcode=99', *loader, work / 'g++-O3'])
        assert verify(stdout) in summaries and 'ERROR SUMMARY: 0 errors from 0 contexts' in stderr
        assert 'in use at exit: 0 bytes in 0 blocks' in stderr
    cbp = work / 'public-cbp'
    kit = cold / 'cbp'
    record('build-upstream', ['g++','-std=c++17','-O3','-g1','-I',kit,stage/'cond_branch_predictor_interface.cc',
        stage/'my_cond_branch_predictor.cc',kit/'lib/libcbp.a','-lz','-o',cbp])
    symbols = subprocess.check_output(['nm','-C',cbp],text=True)
    assert not re.search(r'^\w+ [bBdD] nRUNLTS::', symbols, re.M), 'mutable namespace data symbol'
    for label, trace in [('fp10k',cold/'fp10k.gz'),('full-fp',kit/'sample_traces/fp/sample_fp_trace.gz')]:
        stdout, _ = record(label, [cbp, trace])
        assert stdout == control[f'{label}-three_fields-0']['stdout'], label
    doc = dict(records=records, streams=streams, fingerprints=sorted(summaries),
               candidate_source_sha256={f.name:sha(f.read_bytes()) for f in sorted(stage.iterdir())},
               jemalloc_sha256=sha(args.jemalloc.read_bytes()), cold_transition_sha256=expected)
    (work/'reset-records.json.gz').write_bytes(gzip.compress(json.dumps(doc,sort_keys=True).encode(),mtime=0))
    print(f'{len(records)} commands verified', *summaries, sep='\n')


if __name__ == '__main__':
    main()
