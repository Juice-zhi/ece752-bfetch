"""Record one complete fetch/decode/resolve example in each instrumented build."""
import argparse
import shutil
import subprocess
from pathlib import Path

from integration import ROOT, replace

def run(staged, scratch, trace, witness):
    for label in ('base', 'candidate'):
        # Copy the already instrumented source and build products. Rebuild the adapter.
        dest = scratch / label
        shutil.copytree(staged[label] / 'cbp2025', dest)
        probe = dest / 'integration_probe.h'
        anchor = '    ++events;'
        replace(probe, anchor, '''    if (seq == 566)
        std::fprintf(stderr, "TIMING arch %c seq=%llu pc=%llx args=%llu,%llu,%llu seed=%016llx\\n",
                     kind, (unsigned long long)seq, (unsigned long long)pc, (unsigned long long)a,
                     (unsigned long long)b, (unsigned long long)c, (unsigned long long)seed());
''' + anchor)
        anchor = '    if (entry) {'
        replace(probe, anchor, '''    if (seq == 566)
        std::fprintf(stderr, "TIMING decode %s seq=%llu pc=%llx stamp=%llu seed=%016llx\\n",
                     entry ? "enter" : "leave", (unsigned long long)seq, (unsigned long long)pc,
                     (unsigned long long)cycle, (unsigned long long)seed());
''' + anchor)
        for name in ('cbp', 'cond_branch_predictor_interface.o'):
            (dest / name).unlink()
        subprocess.run(['make', '-s', 'cbp'], cwd=dest, check=True)
        print(label, file=witness)
        p = subprocess.run([dest/'cbp','-b','-N','-B','oracle','-L','32','-K',
             'brtc=4096,mht=2048,width=4,probe=64,shadow=1', trace], capture_output=True, text=True, check=True)
        rows = [s for s in p.stderr.splitlines() if s.startswith('TIMING')]
        assert len(rows) == 5 and 'decode enter' in rows[0] and 'decode leave' in rows[1]
        assert (rows[0].split('seed=')[1] == rows[1].split('seed=')[1]) == (label == 'candidate')
        print(*rows, sep='\n', file=witness)

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('base','candidate','scratch','log'):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    args.scratch.mkdir(parents=True, exist_ok=False)
    trace = args.scratch.resolve()/'phased.gz'
    subprocess.run(['python3',ROOT/'audit/predictors/loop_trace.py',trace,'phased'],check=True)
    with args.log.open('w') as witness:
        run({'base':args.base, 'candidate':args.candidate},args.scratch.resolve(),trace,witness)
