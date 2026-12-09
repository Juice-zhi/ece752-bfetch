"""Parse CBP2025 simulator logs into one CSV row per run.

Logs are expected at <root>/<config>/<category>/<trace>.log, as written by the run scripts.
Usage: python scripts/parse_logs.py results/round1 results/round1/runs.csv

Under perfect branch prediction (-b) the core never stalls on a misprediction, but cond_misp
still counts the bundled predictor's own mispredictions, since the predictor keeps training.
"""
import csv
import re
import sys
from pathlib import Path

SCALARS = {
    'instructions': r'^instructions\s*=\s*(\d+)',
    'cycles': r'^cycles\s*=\s*(\d+)',
    'ipc': r'^IPC\s*=\s*([\d.]+)',
    'cyc_wp': r'^CycWP\s*=\s*(\d+)',
    'pf_generated': r'^Num Prefetches generated :(\d+)',
    'pf_issued': r'^Num Prefetches issued :(\d+)',
    # B-Fetch section (empty when B-Fetch is off)
    'bf_lookaheads': r'^Lookaheads started :(\d+)',
    'bf_depth': r'^Avg lookahead depth :([\d.]+)',
    'bf_onpath_depth': r'^Avg on-path depth :([\d.]+)',
    'bf_stop_conf': r'^Lookahead stop, confidence :(\d+)',
    'bf_stop_brtc': r'^Lookahead stop, BrTC miss :(\d+)',
    'bf_la_cond': r'^Lookahead cond predictions checked :(\d+)',
    'bf_la_correct': r'^Lookahead cond predictions correct :(\d+)',
    'bf_candidates': r'^Prefetch candidates :(\d+)',
    'bf_onpath_cand': r'^Candidates on true path :(\d+)',
    'bf_primary': r'^Primary candidates on true path whose load executes in that block :(\d+)',
    'bf_primary_exact': r'^\s*same block as that load.s real address :(\d+)',
    'bf_filtered': r'^Candidates filtered by per-load filter :(\d+)',
    'bf_issued': r'^Prefetches issued :(\d+)',
    'tourn_cond': r'^Tournament cond branches :(\d+)',
    'tourn_correct': r'^Tournament cond correct :(\d+)',
    'mem_queue_delay': r'^Memory requests: \d+, avg bandwidth queueing delay: ([\d.]+)',
}
CACHE_FIELDS = (('accesses', 'acc'), ('misses', 'miss'), ('pf accesses', 'pf_acc'), ('pf misses', 'pf_miss'),
                ('pf useful', 'pf_useful'), ('pf late', 'pf_late'), ('pf useless', 'pf_useless'), ('pf redundant', 'pf_redundant'))
RETRY_FIELDS = (
    'blocked candidates', 'opportunities', 'eligible', 'recent duplicates',
    'queue duplicates', 'queue full', 'queued', 'issued', 'expired', 'LDST putbacks',
    'useful', 'unused evictions', 'L1 redundant', 'memory requests', 'memory wait cycles',
    'score increases', 'score decreases', 'blocked to allowed', 'allowed to blocked',
    'recovered PCs', 'recovered PCs later allowed',
)


def parse(text):
    # A legacy EOF appears before the statistics. The independent reader total and
    # full-window table appear at the very end, after the other metric windows.
    counts = re.findall(r'^instructions[ \t]*=[ \t]*(\d+)$', text, re.M)
    reader = re.findall(r'^ Read (\d+) instrs[ \t]*$', text, re.M)
    if len(counts) != 1 or reader != counts or not re.search(r'^ Read \d+ instrs[ \t]*\n?\Z', text, re.M):
        raise ValueError('Expected one complete legacy report and matching final read count')
    if len(re.findall(r'^(?:StorageSizeKiB = [0-9.]+ \(\d+ bits\))?EOF$', text, re.M)) != 1:
        raise ValueError('Missing or repeated legacy EOF')
    table = re.findall(r'^-+DIRECT CONDITIONAL BRANCH PREDICTION MEASUREMENTS \(Full Simulation[^\n]+\n'
                       r'[^\n]+\n\s*(\d+)\s+(\d+)\s+([\d.]+)\s+', text, re.M)
    row = {}
    for key, pattern in SCALARS.items():
        values = re.findall(pattern, text, re.M)
        if len(values) > 1:
            raise ValueError(f'Duplicate legacy scalar {key}')
        row[key] = values[0] if values else ''
    if table != [(row['instructions'], row['cycles'], row['ipc'])]:
        raise ValueError('Inconsistent full simulation window')
    if int(row['cycles']) <= 0 or f"{int(row['instructions']) / int(row['cycles']):.4f}" != row['ipc']:
        raise ValueError('Inconsistent full simulation IPC')
    # Archived binaries did not print the retry breakdown. Keep missing values
    # empty so merging old and new logs cannot turn missing data into zeros.
    retry_fields = re.findall(r'^Retry ([^:\n]+) :(\d+)$', text, re.M)
    retry = dict(retry_fields)
    if retry_fields and (len(retry) != len(retry_fields) or set(retry) != set(RETRY_FIELDS)):
        raise ValueError('Incomplete, duplicate or unknown legacy retry counter')
    for field in RETRY_FIELDS:
        row['retry_' + field.lower().replace(' ', '_')] = retry.get(field, '')
    m = re.search(r'^CondDirect\s+(\d+)\s+(\d+)', text, re.M)
    row['cond_br'], row['cond_misp'] = m.groups() if m else ('', '')
    # Measurement sections look like "L1$:" followed by tab-indented "accesses   = N" lines.
    # The configuration lines near the top ("L1$: 128 KB, ...") do not end at the colon, so they never match.
    for level in ('L1', 'L2', 'L3'):
        section = re.search(rf'^{level}\$:\n((?:\t.*\n)+)', text, re.M)
        body = section.group(1) if section else ''
        for field, name in CACHE_FIELDS:
            m = re.search(rf'^\t{field}\s*=\s*(\d+)', body, re.M)
            row[f'{level.lower()}_{name}'] = m.group(1) if m else ''
    return row


def main(root, out_csv):
    rows = []
    for log in sorted(Path(root).glob('*/*/*.log')):
        config, category = log.parts[-3], log.parts[-2]
        row = {'config': config, 'category': category, 'trace': log.stem}
        row.update(parse(log.read_text(errors='replace')))
        rows.append(row)
    if not rows:
        sys.exit(f'no logs under {root}')
    with open(out_csv, 'w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    incomplete = [r for r in rows if not r['ipc']]
    print(f'{len(rows)} runs written to {out_csv}' + (f', {len(incomplete)} without IPC' if incomplete else ''))


if __name__ == '__main__':
    main(*sys.argv[1:3])
