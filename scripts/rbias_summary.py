"""Summarize RUNLTS with projected RBias registers on the corrected simulator.

Usage: python3 scripts/rbias_summary.py [results/rbias] [results/corrected/ideal_disjoint] [results/shadow_v5]
Reads the logs of scripts/run_rbias.sh and of results/rbias/pilot/run.sh, and the earlier runs with
true register values on the historical simulator. Mispredictions are pooled over traces. A change
in them compares the same branches of the same walks. Intervals resample traces with seed 1, 2,000
times for mispredictions and 10,000 times for speed.
"""
import math
import random
import re
import statistics
import sys
from pathlib import Path

RUNS = Path(sys.argv[1] if len(sys.argv) > 1 else 'results/rbias')
BASE = Path(sys.argv[2] if len(sys.argv) > 2 else 'results/corrected/ideal_disjoint')
HISTORICAL = Path(sys.argv[3] if len(sys.argv) > 3 else 'results/shadow_v5')
DEPTHS = ['0-0', '1-1', '2-2', '3-3', '4-7', '8-15', '16-31']
LABELS = ['0', '1', '2', '3', '4-7', '8-15', '16-31', '1-31']
GROUPS = [[d] for d in DEPTHS] + [DEPTHS[1:]]
# The ways to use the projection were compared on these traces first, see results/rbias/pilot/run.sh
PILOT = 'web_21 fp_1 int_21 fp_8 infra_5 infra_8 infra_1 int_15 web_14 compress_0 int_22 infra_7'.split()
# Runs on the oracle's path, where every predictor is scored on the same branches
SCORED = {'shadow_tage': 'TAGE-SC-L', 'shadow_runlts': 'RUNLTS, start values', 'shadow_runlts_rbias': 'RUNLTS, projected',
          'pilot/clear': 'RUNLTS, cleared', 'pilot/seen': 'RUNLTS, selective', 'shadow_runlts_true': 'RUNLTS, true values'}
PARTIAL = {'pilot/path': 'projected, in-flight registers left out', 'pilot/loaded': 'true values that loads decide',
           'pilot/seen-true': 'selective, with true values'}
IPC = re.compile(r'^IPC\s*=\s*([\d.]+)', re.M)
DEPTH = re.compile(r'^Avg lookahead depth :([\d.]+)', re.M)
CHECKED = re.compile(r'^Lookahead cond predictions checked :(\d+)', re.M)
CORRECT = re.compile(r'^Lookahead cond predictions correct :(\d+)', re.M)
SHADOW = re.compile(r'^Shadow core predictor at depth (\d+)-(\d+) : (\d+) checked, (\d+) correct', re.M)
WRITTEN = re.compile(r'^Path writes, (computed|loaded)(, trusted by RBias)? : (\d+), (\d+) projected, (\d+) right', re.M)
VIEW = re.compile(r'^Core view of (all|trusted) registers written (\S+) branches ago : (\d+) unavailable, (\d+) current, (\d+) older', re.M)
READS = re.compile(r'^RBias projected register reads, ([a-z ]+) :(\d+)', re.M)


def load(d):
    out = {}
    for p in sorted(Path(d).rglob('*.log')):
        text = p.read_text(errors='replace')
        if IPC.search(text):
            out[p.stem.replace('_trace', '')] = text
    return out


def gm(xs):
    return math.exp(sum(map(math.log, xs)) / len(xs))


def boot(rows, stat, n, seed=1):
    rng = random.Random(seed)
    vals = sorted(stat([rng.choice(rows) for _ in rows]) for _ in range(n))
    return vals[int(0.025 * n)], vals[int(0.975 * n) - 1]


def row(label, values, form):
    print(f'  {label:42}' + ''.join(format(v, form) if v is not None else f'{"-":>8}' for v in values))


# 1. Accuracy on the oracle's path
logs = {c: load(RUNS / c) for c in list(SCORED) + list(PARTIAL)}
logs = {c: v for c, v in logs.items() if v}


def depths(runs):
    return {t: {f'{a}-{b}': (int(n), int(n) - int(k)) for a, b, n, k in SHADOW.findall(s)} for t, s in runs.items()}


count = {c: depths(v) for c, v in logs.items()}


def branches(c, ts, ds):
    return sum(count[c][t][d][0] for t in ts for d in ds)


def wrong(c, ts, ds):
    return sum(count[c][t][d][1] for t in ts for d in ds)


def change(a, b, ts, ds):
    base = wrong(b, ts, ds)
    return 100 * (wrong(a, ts, ds) / base - 1) if base else None


def same_branches(runs, ts):
    for t in ts:
        for d in DEPTHS:
            assert len({count[c][t][d][0] for c in runs}) == 1, f'{t}: the runs scored different branches'


def without_one(a, b, ts):
    """How far the pooled change depends on a single trace."""
    for label, ds in (('1 to 31', DEPTHS[1:]), ('16 to 31', DEPTHS[-1:])):
        left = sorted((change(a, b, [x for x in ts if x != t], ds), t) for t in ts) if len(ts) > 1 else []
        if left:
            print(f'    pooled at depth {label} with one trace left out: ' +
                  ' to '.join(f'{x:+.1f}% without {t}' for x, t in (left[0], left[-1])))


def compare(a, b, ts):
    print(f'  {SCORED[a]} against {SCORED[b]}, change in mispredictions')
    row('  pooled, %', [change(a, b, ts, g) for g in GROUPS], '+8.1f')
    held_out = [t for t in ts if t not in PILOT]
    if held_out and len(held_out) < len(ts):
        row(f'  pooled, {len(held_out)} traces outside the pilot, %', [change(a, b, held_out, g) for g in GROUPS], '+8.1f')
    ci = [boot(ts, lambda x, g=g: change(a, b, x, g) or 0.0, 2000) for g in GROUPS]
    row('  95% interval, low', [lo for lo, _ in ci], '+8.1f')
    row('  95% interval, high', [hi for _, hi in ci], '+8.1f')
    each = [[x for x in (change(a, b, [t], g) for t in ts) if x is not None] for g in GROUPS]
    row('  median trace, %', [statistics.median(x) for x in each], '+8.1f')
    row('  traces at least 1% better', [sum(x <= -1 for x in xs) for xs in each], '8d')
    row('  traces at least 1% worse', [sum(x >= 1 for x in xs) for xs in each], '8d')
    without_one(a, b, ts)
    extreme = sorted((change(a, b, [t], DEPTHS[1:]), t) for t in ts if wrong(b, [t], DEPTHS[1:]))
    print('    extremes at depth 1 to 31: ' + ', '.join(f'{t} {x:+.1f}%' for x, t in extreme[:4] + extreme[-4:]))


main = [c for c in SCORED if c in logs]
traces = sorted(set.intersection(*(set(count[c]) for c in main))) if main else []
if traces and 'shadow_runlts' in main:
    same_branches(main, traces)
    print(f'== mispredictions per 1000 conditional branches by lookahead depth, {len(traces)} traces')
    row('', LABELS, '>8')
    row('branches, millions', [branches(main[0], traces, g) / 1e6 for g in GROUPS], '8.1f')
    for c in main:
        row(SCORED[c], [1000 * wrong(c, traces, g) / branches(c, traces, g) for g in GROUPS], '8.2f')
    if 'shadow_tage' in main:
        print('  RUNLTS against TAGE-SC-L, pooled change in mispredictions, %')
        for c in main[1:]:
            row('  ' + SCORED[c], [change(c, 'shadow_tage', traces, g) for g in GROUPS], '+8.1f')
    for c in main:
        if c not in ('shadow_tage', 'shadow_runlts'):
            compare(c, 'shadow_runlts', traces)
    if {'pilot/seen', 'pilot/clear'} <= set(main):
        compare('pilot/seen', 'pilot/clear', traces)

if 'shadow_runlts_rbias' in logs:
    runs = logs['shadow_runlts_rbias']
    print(f'\n== registers the crossed block wrote, and their projection for the next branch, {len(runs)} traces')
    print(f'  {"":44}{"millions":>9}{"share":>8}{"projected":>11}{"right":>8}')
    score = {}
    for s in runs.values():
        for kind, trusted, *n in WRITTEN.findall(s):
            cell = score.setdefault((bool(trusted), kind), [0, 0, 0])
            for i in range(3):
                cell[i] += int(n[i])
    for trusted, label in ((False, 'at every branch, '), (True, 'where RBias trusts the register, ')):
        total = [score[trusted, 'computed'][i] + score[trusted, 'loaded'][i] for i in range(3)]
        for kind, v in (('computed', score[trusted, 'computed']), ('loaded', score[trusted, 'loaded']), ('all', total)):
            print(f'  {label + kind:44}{v[0] / 1e6:9.1f}{100 * v[0] / max(1, total[0]):7.1f}%{100 * v[1] / max(1, v[0]):10.1f}%{100 * v[2] / max(1, v[0]):7.1f}%')
for c, label in (('shadow_runlts_rbias', 'projected'), ('pilot/seen', 'selective')):
    total = {}
    for s in logs.get(c, {}).values():
        for kind, n in READS.findall(s):
            total[kind] = total.get(kind, 0) + int(n)
    if total:
        n, scored = sum(total.values()), sum(branches(c, count[c], g) for g in GROUPS[1:-1])
        print(f'  {label}: RBias asks for {n / scored:.2f} changed registers per conditional branch from depth 1 on, ' +
              ', '.join(f'{k} {100 * v / n:.1f}%' for k, v in total.items()))

# The oracle must drive every scored run identically
oracle = load(BASE / 'bf_oracle')
print('\n== scored runs with the IPC of bf_oracle')
for c, v in logs.items():
    common = [t for t in v if t in oracle]
    same = sum(IPC.search(v[t]).group(1) == IPC.search(oracle[t]).group(1) for t in common)
    print(f'  {c:22}{same} of {len(common)}')

# 2. Speed with RUNLTS driving the lookahead
nopf, base = load(BASE / 'nopf'), load(BASE / 'bf_runlts')


def ipc(s):
    return float(IPC.search(s).group(1))


def accuracy(s):
    n = int(CHECKED.search(s).group(1))
    return 100 * int(CORRECT.search(s).group(1)) / n if n else None


gain = {t: ipc(oracle[t]) / ipc(nopf[t]) - 1 for t in oracle if t in nopf}
focus = sorted(t for t, g in gain.items() if g >= 0.05)
ARMS = {'runlts_rbias': 'projected', 'pilot/drive-clear': 'cleared', 'pilot/drive-seen': 'selective', 'pilot/drive-true': 'true values',
        'runlts_addr': 'projected addresses', 'runlts_both': 'both'}
arms = {'start values': base} | {name: load(RUNS / c) for c, name in ARMS.items()}
arms = {c: v for c, v in arms.items() if v}
print(f'\n== RUNLTS drives the lookahead. Speedup over no prefetching, and against start values, which is bf_runlts')
for c, v in arms.items():
    ts = sorted(t for t in v if t in nopf)
    s = [ipc(v[t]) / ipc(nopf[t]) for t in ts]
    acc = [a for a in (accuracy(v[t]) for t in ts) if a is not None]
    depth = [float(DEPTH.search(v[t]).group(1)) for t in ts]
    print(f'  {c:20}{len(ts):4d} traces, geomean {100 * (gm(s) - 1):+.2f}%, slower>1% on {sum(x < 0.99 for x in s)}, '
          f'mean lookahead accuracy {sum(acc) / len(acc):.2f}%, mean depth {sum(depth) / len(depth):.2f}')
    if v is not base:
        r = sorted((ipc(v[t]) / ipc(base[t]), t) for t in ts)
        lo, hi = boot([x for x, _ in r], gm, 10000)
        print(f'{"":22}against start values {100 * (gm([x for x, _ in r]) - 1):+.3f}%, interval {100 * (lo - 1):+.3f} to {100 * (hi - 1):+.3f}, '
              f'better>1% on {sum(x > 1.01 for x, _ in r)}, worse>1% on {sum(x < 0.99 for x, _ in r)}, extremes ' +
              ', '.join(f'{t} {100 * (x - 1):+.2f}%' for x, t in r[:2] + r[-2:]))
print('  focus traces: IPC against start values, change in lookahead accuracy in points, change in depth')
print(f'    {"":10}{"oracle":>8}{"start":>8}{"depth":>7}' + ''.join(f'{c:>24}' for c in arms if c != 'start values'))
for t in focus:
    line = f'    {t:10}{100 * gain[t]:7.1f}%{100 * (ipc(base[t]) / ipc(nopf[t]) - 1):7.1f}%{float(DEPTH.search(base[t]).group(1)):7.1f}'
    for c, v in arms.items():
        if c == 'start values':
            continue
        if t not in v:
            line += f'{"-":>24}'
            continue
        a, b = v[t], base[t]
        line += f'{100 * (ipc(a) / ipc(b) - 1):+10.2f}%{accuracy(a) - accuracy(b):+7.2f}{float(DEPTH.search(a).group(1)) - float(DEPTH.search(b).group(1)):+6.2f}'
    print(line)
deep = re.compile(r'^Lookahead cond at depth (\d+)-(\d+) : (\d+) checked', re.M)
for name, v in (('RUNLTS', base), ('the oracle', oracle)):
    n = {}
    for s in v.values():
        for a, b, k in deep.findall(s):
            n[f'{a}-{b}'] = n.get(f'{a}-{b}', 0) + int(k)
    print(f'  share of the checked lookahead predictions at depth 16 to 31 when {name} drives: {100 * n["16-31"] / sum(n.values()):.1f}%')

# 3. True values on the historical simulator, the source of the status report's 6%
old = {c: depths(load(HISTORICAL / c)) for c in ('runlts', 'runlts_fresh')}
if old['runlts_fresh']:
    SCORED |= {'historical': 'start values', 'historical_true': 'true values, historical simulator'}
    count |= {'historical': old['runlts'], 'historical_true': old['runlts_fresh']}
    ts = sorted(set(old['runlts_fresh']) & set(old['runlts']))
    print(f'\n== true values against start values on the historical simulator, {len(ts)} traces')
    row('  pooled change in mispredictions, %', [change('historical_true', 'historical', ts, g) for g in GROUPS], '+8.1f')
    without_one('historical_true', 'historical', ts)
    both = [t for t in ts if t in count.get('shadow_runlts_true', {}) and t in count.get('shadow_runlts', {})]
    if both:
        row(f'  the corrected simulator on {len(both)} of them, %', [change('shadow_runlts_true', 'shadow_runlts', both, g) for g in GROUPS], '+8.1f')
        without_one('shadow_runlts_true', 'shadow_runlts', both)

# 4. All variants on the 12 pilot traces
cells = [c for c in ('shadow_runlts_rbias', 'pilot/path', 'pilot/clear', 'pilot/seen', 'pilot/seen-true', 'shadow_runlts_true', 'pilot/loaded') if c in logs]
ts = sorted(set.intersection(set(PILOT), set(count.get('shadow_runlts', {})), *(set(count[c]) for c in cells)))
if ts:
    same_branches(cells + ['shadow_runlts'], ts)
    print(f'\n== every variant on the pilot traces, pooled change in mispredictions against start values, %, {len(ts)} traces')
    print(f'  {"":42}' + ''.join(f'{x:>8}' for x in LABELS) + '  better, worse by 1%')
    for c in cells:
        label = PARTIAL.get(c) or SCORED[c][8:]
        each = [change(c, 'shadow_runlts', [t], DEPTHS[1:]) for t in ts]
        print(f'  {label:42}' + ''.join(f'{change(c, "shadow_runlts", ts, g):+8.1f}' for g in GROUPS) +
              f'{sum(x <= -1 for x in each):7d}, {sum(x >= 1 for x in each)}')
view, runs = {}, load(RUNS / 'pilot' / 'core_view')
for s in runs.values():
    for which, age, *n in VIEW.findall(s):
        cell = view.setdefault((which, age), [0, 0, 0])
        for i in range(3):
            cell[i] += int(n[i])
if view:
    ages = list(dict.fromkeys(a for _, a in view))
    print(f'\n== what RBias holds in the core when it predicts, by branches since the register was written, {len(runs)} traces, %')
    print(f'  {"":42}' + ''.join(f'{a:>8}' for a in ages) + f'{"0-15":>8}')
    for which in ('all', 'trusted'):
        young = [sum(view[which, a][i] for a in ages[:6]) for i in range(3)]
        for i, kind in enumerate(('no value', 'the current value', 'an older value')):
            print(f'  {which + " registers, " + kind:42}' + ''.join(f'{100 * view[which, a][i] / max(1, sum(view[which, a])):8.1f}' for a in ages) +
                  f'{100 * young[i] / max(1, sum(young)):8.1f}')
