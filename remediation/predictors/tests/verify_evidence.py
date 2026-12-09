"""Verify the checked-in predictor measurements offline, without external source."""
import gzip
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

TESTS = Path(__file__).resolve().parent
REPORT = TESTS.parent
ROOT = REPORT.parents[1]
EVIDENCE = REPORT / 'evidence'


def archive(name):
    return json.loads(gzip.decompress((EVIDENCE / name).read_bytes()))


def sha(data):
    return hashlib.sha256(data).hexdigest()


def require(test, message):
    if not test:
        raise ValueError(message)


def public_streams():
    native = archive('public/native.json.gz')
    alloc = archive('public/allocator.json.gz')
    reset = archive('public/reset.json.gz')
    for group in (native, alloc, reset):
        for key, value in group['streams'].items():
            require(sha(value.encode()) == key, f'corrupt public stream {key}')
    for key, row in native['records'].items():
        if 'stdout_sha256' in row:
            require(all(row[k] in native['streams'] for k in ('stdout_sha256','stderr_sha256')), key)
    for group, rows in ((alloc,alloc['records']), (reset,reset['records'].values())):
        for row in rows:
            require(all(row[k] in group['streams'] for k in ('stdout','stderr')), 'missing public stream')
    for variant, fill, cycles, misses in [('stock',0,192152,1075), ('stock',1,193898,1125),
                                           ('three_fields',0,192152,1075), ('three_fields',1,192152,1075)]:
        key = native['records'][f'full-fp-{variant}-{fill}']['stdout_sha256']
        output = native['streams'][key]
        require(re.search(rf'^cycles\s*= {cycles}$', output, re.M), 'public FP cycles')
        require(re.search(rf'^CondDirect\s+111265\s+{misses}\b', output, re.M), 'public FP misses')
    control = native['records']['full-fp-three_fields-0']['stdout_sha256']
    require(control == native['records']['full-fp-three_fields-1']['stdout_sha256'], 'source fill control')
    require(reset['records']['full-fp']['stdout'] == control, 'instance-owned full report differs')
    require(len(reset['records']) == 58 and len(reset['fingerprints']) == 1, 'public reset coverage')
    mem = reset['streams'][reset['records']['memcheck-leaks']['stderr']]
    require('ERROR SUMMARY: 0 errors' in mem and 'in use at exit: 0 bytes' in mem, 'public reset Memcheck')
    require(len(alloc['records']) == 24 and alloc['distinct_cold_streams'] == {'stock':3,'three_fields':1},
            'allocator controls')


def main():
    stage = archive('integration/final-rebuild.json.gz')['manifest']
    for path, digest in stage['sources'].items():
        require(sha((ROOT/'cbp2025'/path).read_bytes()) == digest, f'final source differs at {path}')
    for path, digest in stage['probe_headers'].items():
        require(sha((TESTS/path).read_bytes()) == digest, f'instrumentation differs at {path}')
    for script, args in [
        ('integration_verify.py', [EVIDENCE/'integration']),
        ('integration_rebuild.py', ['verify', EVIDENCE/'integration']),
        ('frozen_reports.py', ['--verify', EVIDENCE/'frozen/reports.json.gz']),
        ('frozen_allocators.py', [EVIDENCE/'frozen/allocators.json.gz']),
        ('frozen_check_states.py', [EVIDENCE/'frozen/states.json.gz']),
    ]:
        run = subprocess.run([sys.executable, TESTS/script, *args], text=True, capture_output=True)
        if run.returncode:
            raise RuntimeError(f'{script}\n{run.stdout}\n{run.stderr}')
        print(f'PASS {script}')
    clang = archive('review/clang-integrated.json.gz')['runs']
    require(len(clang) == 6, 'Clang simulator coverage')
    for row in clang:
        require(row['exit'] == 0 and row['stderr'] == '', 'Clang simulator exit')
        require(sha(row['stdout'].encode()) == row['gcc_stdout_sha256'], 'Clang/GCC full stdout')
    public_streams()
    cmds = archive('tage/directed.json.gz')['commands']
    failures = [row for row in cmds if row['status'] != 0]
    require(len(failures) == 2 and all('FAIL ' in row['stderr'] for row in failures), 'TAGE negative controls')
    require(any('ERROR SUMMARY: 0 errors from 0 contexts' in row['stderr'] for row in cmds), 'TAGE Memcheck')
    for doc in REPORT.rglob('*.md'):
        for link in re.findall(r'\]\(([^)\s]+)\)', doc.read_text()):
            if '://' in link or link.startswith('#'):
                continue
            require((doc.parent/link.split('#', 1)[0]).exists(), f'{doc.name}: missing {link}')
    print('PASS final production source hashes, public RUNLTS records, TAGE controls and local report links')


if __name__ == '__main__':
    main()
