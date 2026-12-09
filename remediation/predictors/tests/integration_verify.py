"""Verify archived clean/native and state-probed reports for the local predictor checks."""
import argparse
import difflib
import gzip
import json
from pathlib import Path
import re
import sys

from integration import cases, sha, ROOT

sys.path.insert(0, str(ROOT / 'scripts'))
from parse_logs import parse

EXPECTED_N = {'fp': 997741, 'int': 997301, 'phased': 14913}
SHADOW = re.compile(r'^Shadow (?:register values : .*|core predictor at depth \d+-\d+ : \d+ checked, \d+ correct)\n$')


def verify(condition, message):
    if not condition:
        raise ValueError(message)


def common_report(row):
    lines = row['stdout'].splitlines(keepends=True)
    shadow_lines = [l for l in lines if SHADOW.fullmatch(l)]
    _, _, mode, shadow, _ = row['case']
    verify(len(shadow_lines) == (9 if shadow and mode == 'oracle' else 0), row['case'])
    if shadow_lines:
        depths = [int(l.split(' : ')[1].split()[0]) for l in shadow_lines[1:]]
        verify(sum(depths) > 0, 'unexercised shadow scoring')
    return ''.join(l for l in lines if not SHADOW.fullmatch(l))


def compare(a, b, description):
    if a != b:
        changes = ''.join(difflib.unified_diff(a.splitlines(True), b.splitlines(True), n=0))
        raise ValueError(description + '\n' + changes[:4000])


def arch(row):
    return '\n'.join(s for s in row['stderr'].splitlines() if s.startswith('ARCH '))


def verify_all(path):
    data = {}
    for variant in ['base','candidate']:
        for kind in ['native','diagnostic']:
            with gzip.open(path/f'{variant}-{kind}.json.gz','rt') as f:
                file = json.load(f)
            rows = {tuple(r['case']): r for r in file['runs']}
            verify(len(file['runs']) == len(rows) and rows.keys() == set(cases()), 'case coverage')
            data[variant,kind] = rows
            for case, row in rows.items():
                trace, timing, mode, shadow, depth = case
                if trace in ('fp','int'):
                    verify(row['trace_hash'] == sha(ROOT/f'cbp2025/sample_traces/{trace}/sample_{trace}_trace.gz'), case)
                metrics = parse(row['stdout'])
                verify(row['exit'] == 0 and metrics['instructions'] == str(EXPECTED_N[trace]), case)
                verify(row['stdout'].splitlines().count('EOF') == 1 and int(metrics['cycles']) > 0, case)
                verify(f'PERFECT_BRANCH_PRED = {int(timing == "perfect")}' in row['stdout'], case)
                if mode != 'off':
                    verify(int(metrics['bf_lookaheads']) > 0, case)
                    if trace == 'phased':
                        verify(int(metrics['bf_issued']) == 0, case)
                    else:
                        verify(int(metrics['bf_issued']) > 0, case)
                    if variant == 'candidate':
                        pending = re.search(r'^Tournament cond branches pending commit :(\d+)$', row['stdout'], re.M)
                        verify(pending and int(metrics['tourn_cond']) + int(pending[1]) == int(metrics['cond_br']),
                               f'training retirement accounting {case}')
                common_report(row)
                if kind == 'native':
                    verify(row['stderr'] == '', case)
                else:
                    native = data[variant,'native'][case]
                    compare(native['stdout'], row['stdout'], f'Instrumented/raw stdout {variant} {case}')
                    verify(len(arch(row).splitlines()) >= 2, f'missing state stream {case}')
                    stats = re.search(r'^DECODE calls=(\d+) seed_changes=(\d+) sampled_state_changes=(\d+)$', row['stderr'], re.M)
                    verify(stats and (int(stats[1]) > 0) == (mode != 'off'), case)
                    if variant == 'candidate':
                        verify(stats[2] == '0' and stats[3] == '0', case)
                if variant == 'candidate' and shadow:
                    ref = rows[(trace,timing,'oracle',0,depth)]
                    compare(common_report(ref), common_report(row), f'Oracle matched full shared report {case}')
                    if kind == 'diagnostic':
                        compare(ref['stderr'], row['stderr'], f'Observer changed architectural events/state {case}')
    before = data['base','diagnostic']
    off = before[('phased','perfect','oracle',0,32)]
    on = before[('phased','perfect','oracle',1,32)]
    verify(parse(off['stdout'])['cond_misp'] == '130' and parse(on['stdout'])['cond_misp'] == '136', 'missing old failure')
    verify('ESCAPE seq=566 ' in on['stderr'] and arch(off) != arch(on), 'original failure not detected')
    print('Four complete archives, 42 configurations each. All 84 native/instrumented full report pairs match.')
    print('Candidate: all 16 matched shadow on/off pairs per build preserve every shared report line.')
    print('All candidate observer pairs preserve the ordered event stream and sampled architecture, zero decode seed escapes.')
    print('Baseline phased witness: shadow 0/1 misses 130/136; first recorded seed escape at seq=566.')
    print('B-Fetch disabled controls: base and candidate ordered event-stream digests and first differing checkpoint.')
    for trace in ('fp','int','phased'):
        for timing in ('perfect','real'):
            key = (trace,timing,'off',0,32)
            old = arch(before[key]).splitlines()
            new = arch(data['candidate','diagnostic'][key]).splitlines()
            first = next((a.split()[1] for a,b in zip(old,new) if a.split()[1:3] != b.split()[1:3]), '-')
            old_count, old_digest = old[-1].split()[1:3]
            new_count, new_digest = new[-1].split()[1:3]
            changed_lines = sum(1 for item in difflib.ndiff(before[key]['stdout'].splitlines(),
                                data['candidate','diagnostic'][key]['stdout'].splitlines()) if item.startswith('- '))
            print(f'{trace} {timing}: events {old_count}->{new_count} streams {old_digest}->{new_digest}'
                  f', first unequal sampled event {first}, changed/removed old report lines {changed_lines}')
    print('Before/after summary (primary counts; full stdout/stderr in archives)')
    print('trace timing mode:shadow:depth    cycles(base->candidate) misses(base->candidate) issues(base->candidate) old escapes')
    for case, r in before.items():
        trace, timing, mode, shadow, depth = case
        old = parse(r['stdout'])
        new = parse(data['candidate','diagnostic'][case]['stdout'])
        if shadow == 2:
            continue
        escape = re.search(r'DECODE calls=\d+ seed_changes=(\d+)', r['stderr'])[1]
        print(trace, timing, f'{mode}:{shadow}:{depth}',
              *(f'{old[k] or "-"}->{new[k] or "-"}' for k in ['cycles','cond_misp','bf_issued']), escape)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('evidence', type=Path)
    verify_all(p.parse_args().evidence)
