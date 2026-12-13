"""Check and summarize the sweeps of scripts/run_sens_corrected.sh next to the corrected main study.

Usage: python3 scripts/sens_corrected_summary.py [results/sens_corrected] [results/corrected/ideal_disjoint]

A gain is the geometric mean of the IPC against no prefetching at the same main memory bandwidth. The
main study is the point with threshold 0.75, tables 4096/2048 and unlimited bandwidth. Its oracle also
serves the threshold sweep, because no threshold stops the oracle. The focus set is the one of the main
study, the traces where its oracle gains at least 5%. Intervals resample traces 10,000 times with seed 1.
"""
import math
import random
import re
import statistics as st
import sys
from pathlib import Path

SENS = Path(sys.argv[1] if len(sys.argv) > 1 else 'results/sens_corrected')
MAIN = Path(sys.argv[2] if len(sys.argv) > 2 else 'results/corrected/ideal_disjoint')
PREDICTORS = ('oracle', 'tourn', 'tage', 'runlts')
REAL = PREDICTORS[1:]
ALL = PREDICTORS + ('stride',)
NAMES = {'oracle': 'oracle', 'tourn': 'tournament', 'tage': 'TAGE-SC-L', 'runlts': 'RUNLTS', 'stride': 'stride'}
MAIN_DIRS = {'nopf': 'nopf', 'stride': 'stride', 'oracle': 'bf_oracle', 'tourn': 'bf_tourn', 'tage': 'bf_tage', 'runlts': 'bf_runlts'}
LABELS = {'main': 'main study', 'C0.5': 'threshold 0.5', 'C0.6': 'threshold 0.6', 'C0.9': 'threshold 0.9',
          'T256': 'tables 256/128', 'T1024': 'tables 1024/512', 'W10': '10 cycles per block', 'W20': '20 cycles per block'}
PAT = {
    'instructions': r'^instructions = (\d+)', 'cycles': r'^cycles\s*=\s*(\d+)',
    'disambiguation': r'^MEMORY_DISAMBIGUATION = (\S+)', 'perfect': r'^PERFECT_BRANCH_PRED = (\d)',
    'bandwidth': r'^Main Memory bandwidth: (.+)$', 'stride': r'^STRIDE Prefetcher = (\d)', 'bfetch': r'^BFETCH = (\d)',
    'lookahead': r'^BFETCH_LOOKAHEAD_PREDICTOR = (\S+)', 'threshold': r'^BFETCH_CONF_THRESHOLD = (\S+)',
    'brtc': r'^BFETCH_BRTC_ENTRIES = (\d+)', 'mht': r'^BFETCH_MHT_ENTRIES = (\d+)', 'width': r'^BFETCH_LOOKAHEAD_WIDTH = (\d+)',
    'limit': r'^BFETCH_MAX_DEPTH = (\d+)', 'filter': r'^BFETCH_PER_LOAD_FILTER = (\d)', 'probe': r'^BFETCH_PROBE_PERIOD = (\d+)',
    'walks': r'^Lookaheads started\s*:(\d+)', 'depth': r'^Avg lookahead depth\s*:([\d.]+)',
    'checked': r'^Lookahead cond predictions checked\s*:(\d+)', 'correct': r'^Lookahead cond predictions correct\s*:(\d+)',
    'stop_conf': r'^Lookahead stop, confidence\s*:(\d+)', 'stop_brtc': r'^Lookahead stop, BrTC miss\s*:(\d+)',
    'requests': r'^Memory requests: (\d+)', 'wait': r'avg bandwidth queueing delay: ([\d.]+)',
}
PAT = {k: re.compile(v, re.M) for k, v in PAT.items()}


def load(folder):
    out = {}
    for path in sorted(Path(folder).rglob('*.log')):
        text = path.read_text(errors='replace')
        row = {key: m.group(1) if (m := pattern.search(text)) else None for key, pattern in PAT.items()}
        row['ipc'] = int(row['instructions']) / int(row['cycles'])
        out[path.stem.replace('_trace', '')] = row
    return out


def expected(setting, config):
    """What a log must print, from the name of its folder."""
    want = {'disambiguation': 'ideal_disjoint', 'perfect': '1', 'stride': '1' if config == 'stride' else '0',
            'bfetch': '1' if config in PREDICTORS else '0',
            'bandwidth': f'one L3 block every {setting[1:]} cycles' if setting.startswith('W') else 'unlimited'}
    if config in PREDICTORS:
        brtc, mht = {'T256': ('256', '128'), 'T1024': ('1024', '512')}.get(setting, ('4096', '2048'))
        want.update(lookahead={'oracle': 'oracle', 'tourn': 'tournament'}.get(config, 'core'), brtc=brtc, mht=mht,
                    width='4', limit='32', filter='1', probe='0')
    return want


def gm(values):
    values = list(values)
    return math.exp(sum(map(math.log, values)) / len(values))


def percent(ratio, digits=2):
    return f'{100 * (ratio - 1):+.{digits}f}%'


def interval(ratios, n=10000):
    rng = random.Random(1)
    logs = [math.log(x) for x in ratios]
    means = sorted(sum(rng.choices(logs, k=len(logs))) / len(logs) for _ in range(n))
    return f'{percent(math.exp(means[int(0.025 * n)]))} to {percent(math.exp(means[int(0.975 * n) - 1]))}'


runs = {('main', config): load(MAIN / folder) for config, folder in MAIN_DIRS.items()}
for folder in sorted(p for p in SENS.iterdir() if p.is_dir()):
    runs[tuple(folder.name.split('_'))] = load(folder)
traces = sorted(runs['main', 'nopf'])

problems = []
for (setting, config), rows in runs.items():
    if sorted(rows) != traces:
        problems.append(f'{setting}_{config}: {len(rows)} traces instead of {len(traces)}')
    for trace, row in rows.items():
        bad = [key for key, value in expected(setting, config).items() if row[key] != value]
        if config in PREDICTORS and float(row['threshold']) != (float(setting[1:]) if setting.startswith('C') else 0.75):
            bad.append('threshold')
        if row['instructions'] != runs['main', 'nopf'][trace]['instructions']:
            bad.append('instructions')
        if bad:
            problems.append(f'{setting}_{config} {trace}: unexpected {", ".join(bad)}')
swept = [rows for (setting, _), rows in runs.items() if setting != 'main']
print(f'{sum(map(len, swept))} logs in {len(swept)} configurations, {len(traces)} traces, {len(problems)} problems')
print(*problems, sep='\n', end='\n' if problems else '')

# gains[setting, config][trace] = IPC against no prefetching at the same bandwidth
gains = {}
for (setting, config), rows in runs.items():
    base = runs[setting if setting.startswith('W') else 'main', 'nopf']
    if config != 'nopf':
        gains[setting, config] = {t: rows[t]['ipc'] / base[t]['ipc'] for t in traces}
focus = [t for t in traces if gains['main', 'oracle'][t] >= 1.05]
big = [t for t in focus if gains['main', 'oracle'][t] >= 1.5]
print(f'focus set: {" ".join(focus)}')
print(f'traces where the oracle gains at least 50%: {" ".join(big)}')


def table(title, cell, columns=PREDICTORS, settings=tuple(LABELS)):
    print(f'\n{title}\n  {"":20s}' + ''.join(f'{NAMES[c]:>15s}' for c in columns))
    for s in settings:
        print(f'  {LABELS[s]:20s}' + ''.join(f'{cell(s, c) if (s, c) in runs else "-":>15s}' for c in columns))


def mean(value):
    return lambda s, c: f'{st.mean(value(row) for row in runs[s, c].values()):.1f}'


def traffic(s, c):
    rows, base = runs[s, c], runs[s, 'nopf']
    pooled = sum(int(r['requests']) for r in rows.values()) / sum(int(r['requests']) for r in base.values())
    return f'{percent(pooled, 1)}, {percent(st.median(int(rows[t]["requests"]) / int(base[t]["requests"]) for t in traces), 1)}'


def traffic_of_slow(s, c):
    slow = [int(runs[s, c][t]['requests']) / int(runs[s, 'nopf'][t]['requests']) for t in traces if gains[s, c][t] < 0.99]
    return percent(st.median(slow), 0) if slow else '-'


table(f'geomean gain, {len(traces)} traces', lambda s, c: percent(gm(gains[s, c].values())), ALL)
table(f'geomean gain without {", ".join(big)}', lambda s, c: percent(gm(gains[s, c][t] for t in traces if t not in big)), ALL)
table(f'geomean gain on the {len(focus)} focus traces', lambda s, c: percent(gm(gains[s, c][t] for t in focus), 1), ALL)
table('traces more than 1% faster, more than 1% slower than no prefetching',
      lambda s, c: f'{sum(x > 1.01 for x in gains[s, c].values())}, {sum(x < 0.99 for x in gains[s, c].values())}', ALL)
table('slowest trace against no prefetching',
      lambda s, c: (lambda t: f'{t} {percent(gains[s, c][t], 1)}')(min(traces, key=gains[s, c].get)), ALL)
table('lookahead depth in branches, mean over traces', mean(lambda r: float(r['depth'])))
table('lookahead accuracy in percent, mean over traces', mean(lambda r: 100 * int(r['correct']) / int(r['checked'])))
table('walks stopped by the confidence check in percent, mean over traces', mean(lambda r: 100 * int(r['stop_conf']) / int(r['walks'])))
table('walks stopped by a BrTC miss in percent, mean over traces', mean(lambda r: 100 * int(r['stop_brtc']) / int(r['walks'])))
print('\nIPC of no prefetching against unlimited bandwidth')
for s in ('W10', 'W20'):
    r = {t: runs[s, 'nopf'][t]['ipc'] / runs['main', 'nopf'][t]['ipc'] for t in traces}
    worst = min(traces, key=r.get)
    print(f'  {LABELS[s]:20s}geomean {percent(gm(r.values()), 1)}, more than 1% slower on {sum(x < 0.99 for x in r.values())} traces, worst {worst} {percent(r[worst], 1)}')
table('memory requests against no prefetching, pooled and median trace', traffic, ALL, ('W10', 'W20'))
table('the same on the traces more than 1% slower, median', traffic_of_slow, ALL, ('W10', 'W20'))

print('\nchange of the gain against the main study, geomean with 95% interval, traces better and worse by 1%, largest changes')
for s in LABELS:
    for c in ALL:
        if s != 'main' and (s, c) in gains:
            change = {t: gains[s, c][t] / gains['main', c][t] for t in traces}
            r = list(change.values())
            top = sorted(traces, key=lambda t: -abs(math.log(change[t])))[:3]
            print(f'  {LABELS[s]:20s}{NAMES[c]:>12s}  {percent(gm(r))}  {interval(r):>18s}  {sum(x > 1.01 for x in r):3d}, {sum(x < 0.99 for x in r):3d}'
                  f'   {", ".join(t + " " + percent(change[t], 1) for t in top)}')

print('\nwithin one setting, geomean IPC ratio with 95% interval')
for s in LABELS:
    cfg = {c: gains[s, c] for c in REAL}
    cfg['oracle'] = gains.get((s, 'oracle'), gains['main', 'oracle'])
    total = {c: 100 * (gm(v.values()) - 1) for c, v in cfg.items()}
    best, worst = max(REAL, key=total.get), min(REAL, key=total.get)
    print(f'  {LABELS[s]}: the three predictors lie {total[best] - total[worst]:.2f} points apart and keep '
          f'{100 * total[worst] / total["oracle"]:.0f}% to {100 * total[best] / total["oracle"]:.0f}% of the oracle gain')
    pairs = [('oracle', best), ('runlts', 'tage'), ('tourn', 'tage'), ('tourn', 'runlts')]
    if (s, 'stride') in gains:
        cfg['stride'] = gains[s, 'stride']
        pairs += [(c, 'stride') for c in PREDICTORS]
    for a, b in pairs:
        r = [cfg[a][t] / cfg[b][t] for t in traces]
        print(f'    {NAMES[a] + " over " + NAMES[b]:28s}{percent(gm(r))}  {interval(r)}')
