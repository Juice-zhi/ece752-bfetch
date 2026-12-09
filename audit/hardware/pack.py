"""Preserve the full simulator stdout and cross-check the observer's baseline arm."""
import gzip
import hashlib
import json
from pathlib import Path
import sys

root = Path(__file__).resolve().parents[2]
scratch, output = map(Path, sys.argv[1:])
records = []
historical = {}
with gzip.open(root / 'results/retry_sample/native-revised.jsonl.gz', 'rt') as f:
    next(f)
    for line in f:
        row = json.loads(line)
        trace, mode, period, bw = row['case']
        if mode == 'oracle' and period in (0, 64) and row['repeat'] == 1:
            historical[trace, bw, period] = row['stdout']
for arm in ('original', 'reindexed'):
    for trace in ('int', 'fp'):
        for bw in (0, 20):
            for period in (0, 64):
                stdout = (scratch / f'{arm}-{trace}-{bw}-{period}.out').read_text()
                row = dict(arm=arm, trace=trace, bandwidth=bw, period=period,
                           sha256=hashlib.sha256(stdout.encode()).hexdigest(), stdout=stdout)
                if arm == 'original' and (trace, bw, period) in historical:
                    row['matches_archived_stdout'] = stdout == historical[trace, bw, period]
                    assert row['matches_archived_stdout'], (trace, bw, period)
                records.append(row)
matches = sum(r.get('matches_archived_stdout', False) for r in records)
assert matches == 6
output.write_bytes(gzip.compress(('\n'.join(map(json.dumps, records)) + '\n').encode(), mtime=0))
print('Stored', len(records), 'full-run reports. All', matches, 'comparable original-arm reports match archived stdout byte-for-byte.')
