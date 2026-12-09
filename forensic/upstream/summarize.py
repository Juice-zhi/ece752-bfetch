"""Parse captured reports and recompute training-window coverage from the upstream CSV."""
import argparse
import csv
from pathlib import Path
from statistics import mean

p = argparse.ArgumentParser()
p.add_argument('raw_logs', type=Path)
p.add_argument('training_results', type=Path)
args = p.parse_args()
for logfile in sorted(args.raw_logs.glob('*.log')):
    lines = logfile.read_text().splitlines()
    for i, line in enumerate(lines):
        if 'DIRECT CONDITIONAL BRANCH PREDICTION MEASUREMENTS (50 Perc' in line:
            row = dict(zip(lines[i+1].split(), lines[i+2].split()))
            print(logfile.name, *[row[k] for k in ['Instr','Cycles','IPC','MispBr','MPKI','CycWP','CycWPPKI']])
with args.training_results.open() as f:
    traces = list(csv.DictReader(f))
over = [int(r['50PercInstr']) - int(r['Instr'])//2 for r in traces]
print('training row count',len(over),'overshoot range',min(over),max(over),'mean',mean(over))
for col in ['50PercMPKI','50PercCycWPPKI']:
    print('training CSV arithmetic mean',col,mean(float(r[col]) for r in traces))
