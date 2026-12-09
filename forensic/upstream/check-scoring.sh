#!/usr/bin/env bash
# Feed collected raw logs through the upstream script's existing-results path.
# Use Python with numpy and pandas, and supply a 6074966 checkout.
set -euo pipefail
upstream=$(cd "$1" && pwd)
test "$(git -C "$upstream" rev-parse HEAD)" = 607496629452740887dc1b90a46834cc90dda1e0
evidence=$(cd "$(dirname "$0")"/evidence && pwd)
scratch=$(mktemp -d)
for case_name in default fill85 fill170; do
  log=int.log
  if [[ $case_name != default ]]; then log=int-$case_name.log; fi
  mkdir -p "$scratch/traces/$case_name" "$scratch/results/$case_name"
  ln -s "$upstream/sample_traces/int/sample_int_trace.gz" "$scratch/traces/$case_name/sample_int_trace.gz"
  cp "$evidence/$log" "$scratch/results/$case_name/sample_int_trace.log"
done
python3 "$upstream/scripts/trace_exec_training_list.py" --trace_dir "$scratch/traces" --results_dir "$scratch/results" > "$scratch/parser-output.txt"
python3 - "$scratch/results/results.csv" <<'CHECK'
import csv
import sys

with open(sys.argv[1]) as fp:
    rows = list(csv.DictReader(fp))
assert {r['Workload'] for r in rows} == {'default', 'fill85', 'fill170'}
for r in rows:
    assert r['Status'] == 'Pass'
    assert (r['50PercMPKI'], r['50PercCycWP'], r['50PercCycWPPKI']) == ('0.2647', '34305', '34.3978')
CHECK
cat "$scratch/results/results.csv"
