"""Recompute every number of the final report from the raw logs and check that main.tex states it.

Usage: python report/check_numbers.py [main.tex] [repository root]
The logs of the sensitivity and register-value runs came with pull requests 5 and 6, so the repository
root must be a checkout of origin/main at 38e5a2d or later. The runs of 2026-12-15 are in the folder
diagnostics next to this script: the stride prefetcher with a longer reach, the repaired perfect data
cache, B-Fetch limited to the list nodes and the measurements on the traces.

Each check names one passage of the report as a template. The script fills in the values it gets
from the logs and then looks for the filled-in passage in main.tex. A wrong number, or a passage
that was reworded without updating this file, is reported as MISSING.

All simulator numbers are trace measurements. The analytical estimates are the curve and the 98.4% of
Figure 3, the 105 KB of the enlarged tables and the regularity of the other slow traces, which comes
from an idealized window model. Intervals resample traces 10,000 times
with seed 1, as in results/sens_corrected/summary.txt and results/corrected/summary.txt. Another seed
or trace order moves their ends by a few hundredths of a point.
"""
import math
import random
import re
import statistics as st
import sys
from pathlib import Path

TEX = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).with_name('main.tex')
ROOT = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(__file__).resolve().parents[1]
C = ROOT / 'results/corrected/ideal_disjoint'
CON = ROOT / 'results/corrected/conservative'
S = ROOT / 'results/sens_corrected'
R = ROOT / 'results/rbias'
H = ROOT / 'results'   # logs of the original timing model
D = Path(__file__).resolve().with_name('diagnostics') / 'logs'
BIG = ('infra_8', 'infra_5', 'int_22')
NUM = r'(-?[\d.]+)'
KEYS = {
    'cycles': r'^cycles\s*=\s*' + NUM, 'insts': r'^instructions\s*=\s*' + NUM,
    'walks': r'^Lookaheads started :' + NUM, 'depth': r'^Avg lookahead depth :' + NUM,
    'stop_conf': r'^Lookahead stop, confidence :' + NUM, 'stop_brtc': r'^Lookahead stop, BrTC miss :' + NUM,
    'checked': r'^Lookahead cond predictions checked :' + NUM, 'correct': r'^Lookahead cond predictions correct :' + NUM,
    'cand': r'^Prefetch candidates :' + NUM, 'filtered': r'^Candidates filtered by per-load filter :' + NUM,
    'recent': r'^Candidates dropped, recently prefetched :' + NUM, 'issued': r'^Prefetches issued :' + NUM,
    'prim': r'^Primary candidates on true path whose load executes in that block :' + NUM,
    'prim_same': r"^  same block as that load's real address :" + NUM,
    'mpki': r'^CondDirect\s+\d+\s+\d+\s+[\d.]+%\s+' + NUM,
}
KEYS = {k: re.compile(v, re.M) for k, v in KEYS.items()}
L1 = {'miss': r'\n\tmisses\s*=\s*(\d+)', 'useful': r'pf useful\s*=\s*(\d+)', 'late': r'pf late\s*=\s*(\d+)',
      'useless': r'pf useless\s*=\s*(\d+)', 'pfmiss': r'\n\tpf misses\s*=\s*(\d+)'}


def log(path):
    text = path.read_text(errors='replace')
    out = {k: float(m.group(1)) for k, x in KEYS.items() if (m := x.search(text))}
    if 'cycles' in out:
        out['ipc'] = out['insts'] / out['cycles']
    start = text.find('\nL1$:\n')
    section = text[start:text.find('\nL2$:\n', start)]
    out.update({k: float(m.group(1)) for k, x in L1.items() if (m := re.search(x, section))})
    return out


def load(d):
    runs = {p.stem.replace('_trace', ''): log(p) for p in sorted(Path(d).rglob('*.log'))}
    runs = {t: v for t, v in runs.items() if 'ipc' in v}
    assert runs, d
    return runs


def gm(xs):
    xs = list(xs)
    return math.exp(sum(map(math.log, xs)) / len(xs))


def boot(rows, stat, n=10000, seed=1):
    """Interval of a statistic, as in scripts/corrected_summary.py."""
    rng = random.Random(seed)
    vals = sorted(stat([rng.choice(rows) for _ in rows]) for _ in range(n))
    return vals[int(0.025 * n)], vals[int(0.975 * n) - 1]


def interval(ratios, n=10000, seed=1):
    """Interval of a geometric mean, as in scripts/sens_corrected_summary.py. The order of the ratios matters."""
    rng = random.Random(seed)
    logs = [math.log(x) for x in ratios]
    means = sorted(sum(rng.choices(logs, k=len(logs))) / len(logs) for _ in range(n))
    return math.exp(means[int(0.025 * n)]), math.exp(means[int(0.975 * n) - 1])


tex = ' '.join(TEX.read_text(encoding='utf-8').split())
bad = 0


def check(template, *values):
    """Compare one passage of the report with the values from the logs."""
    global bad
    want = ' '.join((template % values if values else template).split())
    n = tex.count(want)
    bad += n == 0
    print(('ok      ' if n else 'MISSING ') + want)


def holds(text, condition, detail=''):
    """Check a statement that carries no number of its own, or a rounded one."""
    global bad
    bad += not condition
    print(('ok      ' if condition else 'FALSE   ') + text + (f'  [{detail}]' if detail != '' else ''))


nopf = load(C / 'nopf')
T = sorted(nopf)
small = [t for t in T if t not in BIG]
run = {k: load(C / v) for k, v in {'tourn': 'bf_tourn', 'tage': 'bf_tage', 'runlts': 'bf_runlts', 'oracle': 'bf_oracle',
                                   'stride': 'stride', 'oracle64': 'oracle_p64', 'tage64': 'tage_p64',
                                   'oracleproj': 'oracle_proj', 'tageproj': 'tage_proj'}.items()}
run['stride16'] = load(D / 'stride_reach/all_d16')
run['perfect'] = load(D / 'perfect_cache_fixed/all')
assert len(T) == 105 and all(set(v) == set(T) for v in run.values())
REAL = ('tourn', 'tage', 'runlts')


def gain(v, base=nopf, ts=T):
    return 100 * (gm(v[t]['ipc'] / base[t]['ipc'] for t in ts) - 1)


def paired(a, b, ts=T):
    r = [a[t]['ipc'] / b[t]['ipc'] for t in ts]
    lo, hi = interval(r)
    return [100 * (x - 1) for x in (gm(r), lo, hi)]


def crossing(v, base=nopf):
    r = [v[t]['ipc'] / base[t]['ipc'] for t in T]
    return sum(x > 1.01 for x in r), sum(x < 0.99 for x in r)


g = {k: gain(v) for k, v in run.items()}
gs = {k: gain(v, ts=small) for k, v in run.items()}
print('== Abstract, introduction and main result')
check(r'raise IPC by %.2f\%%, %.2f\%% and %.2f\%%, and we cannot tell them apart', g['tourn'], g['tage'], g['runlts'])
check(r'Even the oracle raises IPC by just %.2f\%%, while a perfect data cache raises it by %.2f\%%', g['oracle'], g['perfect'])
check(r'A stride prefetcher that looks 16 strides ahead gains %.2f\%%, more than B-Fetch with the oracle', g['stride16'])
check(r'B-Fetch raises IPC by %.2f\%% with the tournament predictor, %.2f\%% with TAGE-SC-L and %.2f\%% with RUNLTS', g['tourn'], g['tage'], g['runlts'])
check(r'(%.2f,Tournament) (%.2f,TAGE-SC-L) (%.2f,RUNLTS) (%.2f,Oracle) (%.2f,Stride 2 ahead) (%.2f,Stride 16 ahead)', *(g[k] for k in REAL + ('oracle', 'stride', 'stride16')))
check(r'(%.2f,Tournament) (%.2f,TAGE-SC-L) (%.2f,RUNLTS) (%.2f,Oracle) (%.2f,Stride 2 ahead) (%.2f,Stride 16 ahead)', *(gs[k] for k in REAL + ('oracle', 'stride', 'stride16')))
check(r'A perfect data cache gains %.2f\%%, or %.2f\%% without the three traces', g['perfect'], gs['perfect'])
m, lo, hi = paired(run['runlts'], run['tage'])
check(r'RUNLTS over TAGE-SC-L, is %.2f\%%, with an interval from $%.2f$\%% to %.2f\%%', m, lo, hi)
holds('RUNLTS over TAGE-SC-L is the largest of the three differences, and all three intervals include zero',
      all(abs(paired(run[a], run[b])[0]) <= m and paired(run[a], run[b])[1] < 0 < paired(run[a], run[b])[2]
          for a, b in (('runlts', 'tage'), ('runlts', 'tourn'), ('tourn', 'tage'))))
m, lo, hi = paired(run['oracle'], run['runlts'])
check(r'The oracle gains %.2f\%%. It leads RUNLTS by %.2f\%%, with an interval from %.2f\%% to %.2f\%%', g['oracle'], m, lo, hi)
og = {t: 100 * (run['oracle'][t]['ipc'] / nopf[t]['ipc'] - 1) for t in T}
check(r'Here a perfect data cache gains only %.2f\%%', g['perfect'])
holds('4.3 billion instructions', round(sum(nopf[t]['insts'] for t in T) / 1e9, 1) == 4.3)

print('== Why three traces gain so much')


def text(path):
    return (D / path).read_text(errors='replace')


share = {k: 100 * sum(math.log(run[k][t]['ipc'] / nopf[t]['ipc']) for t in BIG) / sum(math.log(run[k][t]['ipc'] / nopf[t]['ipc']) for t in T) for k in REAL + ('oracle',)}
check(r'About 80\%% of the gain comes from three traces that follow linked lists' % ())
check(r'About 80\%% of the gain comes from infra\_8, infra\_5 and int\_22' % ())
holds('the three traces hold about 80% of the gain, as a share of the summed logarithms', all(78 <= x <= 83 for x in share.values()), ' '.join(f'{k} {x:.1f}' for k, x in share.items()))
check(r'On the other %d traces the oracle gains %.2f\%% and the real predictors gain %.2f\%% to %.2f\%%', len(small), gs['oracle'], min(gs[p] for p in REAL), max(gs[p] for p in REAL))
waits = {t: 100 * (1 - nopf[t]['ipc'] / run['perfect'][t]['ipc']) for t in T}
check(r'A perfect data cache would save %.0f\%%, %.0f\%% and %.0f\%% of their run time, against %.0f\%% on the median of the other traces', *(waits[t] for t in BIG), st.median(waits[t] for t in small))


def steps(trace, pc):
    """Most common distance between two addresses of a load and its share, after the first 10 million instructions."""
    if trace == 'int_22':
        step, part = re.search(rf'load {pc} .*?main step ([+-]\d+) (\d+)%', text(f'window_model/s2_{trace}.txt')).groups()
    else:
        step, part = re.search(rf'load {pc} runs .*?steps: ([+-]\d+) (\d+)%', text(f'trace_loads/{trace}.txt')).groups()
    return int(step), int(part)


def round_length(trace, pc):
    """Instructions per round, from the number of times the load runs after the first 10 million instructions."""
    x = text(f'trace_loads/{trace}.txt')
    return (int(re.search(r'SUMMARY \S+ instrs (\d+)', x).group(1)) - 10e6) / int(re.search(rf'load {pc} runs (\d+)', x).group(1))


LIST = {'infra_8': '4000006affe0', 'infra_5': '4000006affe0', 'int_22': '2a0cd4'}
step = {t: steps(t, pc) for t, pc in LIST.items()}
check(r'%d bytes in %d\%% of the steps on infra\_8 and in %d\%% on infra\_5, and %d bytes in almost all steps on int\_22',
      abs(step['infra_8'][0]), step['infra_8'][1], step['infra_5'][1], abs(step['int_22'][0]))
holds('infra_5 has the same step as infra_8, and int_22 takes its step in at least 99% of the cases', step['infra_5'][0] == step['infra_8'][0] and step['int_22'][1] >= 99, step)
rounds = {}
for t in ('infra_8', 'infra_5'):
    body = text(f'trace_loads/loop_{t}.txt').split('--- one round, ')[1].splitlines()
    rounds[t] = int(body[0].split()[0]), sum('BrOp' in x for x in body[1:])
    assert len(body) - 1 == rounds[t][0], t
check(r'One round of the loop in infra\_8 and infra\_5 has %d branches, and TAGE-SC-L mispredicts about one of them', rounds['infra_8'][1])
holds('the same loop on infra_5', rounds['infra_5'] == rounds['infra_8'], rounds)
miss = {t: run['tage'][t]['mpki'] * round_length(t, LIST[t]) / 1000 for t in ('infra_8', 'infra_5')}
holds('TAGE-SC-L mispredicts about one branch per round', all(.9 < x < 1.1 for x in miss.values()), ' '.join(f'{k} {x:.2f}' for k, x in miss.items()))
check(r'about %.0f rounds of the infra\_8 loop fill its window', 1024 / rounds['infra_8'][0])


def reach(trace, mode):
    """Median distance in list nodes between a prefetch and the newest finished register value."""
    pairs = [(int(d), int(n)) for d, n in re.findall(r'^DIAGDIST \w+ (-?\d+) (\d+)', text(f'only_list/dist.{trace}.{mode}.log'), re.M)]
    total, seen = sum(n for _, n in pairs), 0
    for d, n in sorted(pairs, reverse=True):
        seen += n
        if seen >= total / 2:
            return abs(d) * 64 / abs(step[trace][0])


far = {(t, m): reach(t, m) for t in ('infra_8', 'infra_5') for m in ('core', 'oracle')}
check(r'even a short walk prefetches about %.0f nodes ahead', far['infra_8', 'core'])
check(r'We also run it 16 strides ahead, as far as B-Fetch looks on its two best traces' % ())
holds('the median prefetch for the list lies 16 nodes ahead on infra_8 and infra_5 with TAGE-SC-L and the oracle', all(15.5 < x < 16.5 for x in far.values()), far)
only = {(t, m): log(D / f'only_list/dist.{t}.{m}.log') for t in BIG for m in ('core', 'oracle')}


def keeps(trace, mode, full):
    """Cycles saved with prefetches for the list nodes only, over the cycles that full B-Fetch saves."""
    none, part, whole = (1 / v['ipc'] for v in (nopf[trace], only[trace, mode], run[full][trace]))
    return 100 * (none - part) / (none - whole)


ko, kt = [keeps(t, 'oracle', 'oracle') for t in BIG], [keeps(t, 'core', 'tage') for t in BIG]
check(r'Prefetching only the list nodes keeps at least %.0f\%% of the time saved with the oracle and %.0f\%% with TAGE-SC-L', math.floor(min(ko)), math.floor(min(kt)))
print('        list nodes only, oracle', ' '.join(f'{x:.1f}' for x in ko), 'TAGE-SC-L', ' '.join(f'{x:.1f}' for x in kt))
holds('walks of TAGE-SC-L cross about two branches on infra_8 and infra_5', all(1.7 < run['tage'][t]['depth'] < 2.3 for t in ('infra_8', 'infra_5')), [run['tage'][t]['depth'] for t in ('infra_8', 'infra_5')])
half = [only[t, 'core']['issued'] / only[t, 'oracle']['issued'] for t in ('infra_8', 'infra_5')]
holds('TAGE-SC-L sends about half as many prefetches for the list as the oracle', all(.45 < x < .55 for x in half), ' '.join(f'{x:.2f}' for x in half))
holds('walks of about six branches on int_22', all(5.5 <= run[p]['int_22']['depth'] < 6.5 for p in REAL), [run[p]['int_22']['depth'] for p in REAL])
slow = sorted(t for t in small if waits[t] > 60)
check(r'A perfect data cache would save more than 60\%% of the time on eight other traces too' % ())
holds('eight other traces', len(slow) == 8, slow)
even = {t: float(re.search(r'weighted by the cycles they hold: ([\d.]+)%', text(f'window_model/s2_{t}.txt')).group(1)) for t in slow}
odd = [t for t in slow if even[t] < 50]
holds('six of them rarely follow a fixed step, an estimate from the window model', len(odd) == 6 and max(even[t] for t in odd) < 30, even)
check(r'rarely follow a fixed step, and the oracle gains at most %.1f\%%.', max(og[t] for t in odd))
w18 = [100 * run[k]['int_18']['filtered'] / run[k]['int_18']['cand'] for k in REAL + ('oracle',)]
check(r'Trace int\_18 does follow evenly spaced lists, but the filter drops %.0f\%% of its candidates', w18[-1])
holds('int_18 has an even list and loses 98 to 99% of the candidates with every predictor', even['int_18'] > 90 and all(97.5 < x < 99 for x in w18), ' '.join(f'{x:.1f}' for x in w18))

print('== The stride prefetcher')
check(r'The stride prefetcher gains %.2f\%% with its default reach', g['stride'])
holds('every interval of its difference to B-Fetch includes zero', all(paired(run[p], run['stride'])[1] < 0 < paired(run[p], run['stride'])[2] for p in REAL + ('oracle',)))
check(r'With a reach of 16 strides it gains %.2f\%%, and no trace becomes more than 1\%% slower', g['stride16'])
holds('no trace more than 1% slower with a reach of 16', crossing(run['stride16'])[1] == 0)
other = {d: load(D / f'stride_reach/all_d{d}') for d in (8, 32)}
assert all(set(v) == set(T) for v in other.values())
check(r'Reaches of 8 and 32 gain %.2f\%% and %.2f\%%', *(gain(other[d]) for d in (8, 32)))
holds('no trace more than 1% slower with those reaches either', all(crossing(v)[1] == 0 for v in other.values()))
check(r'A reach of 16 leads B-Fetch with the oracle by %.2f\%%, with an interval from %.2f\%% to %.2f\%%', *paired(run['stride16'], run['oracle']))
ratio = {t: run['stride16'][t]['ipc'] / run['oracle'][t]['ipc'] for t in T}
holds('the oracle stays ahead on the three large traces', all(ratio[t] < 1 for t in BIG))
check(r'but stride leads by more than 1\%% on %d others', sum(x > 1.01 for x in ratio.values()))
check(r'On int\_18 it gains %.0f\%%', 100 * (run['stride16']['int_18']['ipc'] / nopf['int_18']['ipc'] - 1))

print('== Numbers from the B-Fetch paper, Figure 13 and Tables I and II')
own = [a / b for a, b in zip((1.2248, 1.2320, 1.2371, 1.2410), (0.9938, 1.0000, 1.0045, 1.0081))]
holds('B-Fetch adds a speedup of 1.23 at every predictor size', all(round(x, 2) == 1.23 for x in own), ' '.join(f'{x:.4f}' for x in own))
check(r'which lowered its miss rate from 2.95\%% to 2.53\%%' % ())
check(r'We estimate that this takes about %.0f~KB, against %.1f~KB in the paper', 16 * (2.06 + 4.5), 2.06 + 4.5)

print('== Table I, from the settings that every main run printed')
MACHINE = ['FETCH_WIDTH = 16', 'WINDOW_SIZE = 1024', 'NUM_ALU_LANES = 16', 'NUM_LDST_LANES = 8', 'PERFECT_BRANCH_PRED = 1',
           'MEMORY_DISAMBIGUATION = ideal_disjoint', 'L1$: 128 KB, 8-way set-assoc., 64B block size, 3-cycle search latency',
           'L2$: 4 MB, 8-way set-assoc., 64B block size, 12-cycle search latency',
           'L3$: 32 MB, 16-way set-assoc., 128B block size, 50-cycle search latency',
           'Main Memory: 150-cycle fixed search time', 'Main Memory bandwidth: unlimited']
BFETCH = ['BFETCH_BRTC_ENTRIES = 4096', 'BFETCH_MHT_ENTRIES = 2048', 'BFETCH_LOOKAHEAD_WIDTH = 4', 'BFETCH_CONF_THRESHOLD = 0.75',
          'BFETCH_MAX_DEPTH = 32', 'BFETCH_PER_LOAD_FILTER = 1', 'BFETCH_PROBE_PERIOD = 0']
wrong_setup = set()
for d in ('nopf', 'bf_tourn', 'bf_tage', 'bf_runlts', 'bf_oracle'):
    for p in (C / d).rglob('*.log'):
        lines = {x.strip() for x in p.read_text(errors='replace').splitlines()}
        wrong_setup |= {(d, x) for x in MACHINE + (BFETCH if d != 'nopf' else []) if x not in lines}
holds('all 525 main runs used the machine and the B-Fetch settings of Table I', not wrong_setup, sorted(wrong_setup)[:4] or '')
check('Core & 16-wide fetch, 1024-entry window, 16 ALU and 8 memory lanes')
check('L1D, L2 & 128 KB, 8-way, 3 cycles and 4 MB, 8-way, 12 cycles')
check('L3 & 32 MB, 16-way, 128-byte blocks, 50 cycles')
check('Memory & 150 cycles, unlimited bandwidth')
check('BrTC 4096 entries, MHT 2048 entries, 4 branches per cycle')
check('confidence threshold 0.75, at most 32 branches per walk')
size = float(re.search(r'StorageSizeKiB = ([\d.]+)', next((C / 'bf_runlts').rglob('*.log')).read_text(errors='replace')).group(1))
check('RUNLTS %.0f KB', size)

print('== Focus traces')
focus = sorted((t for t in T if og[t] >= 5), key=lambda t: -og[t])
check('Nine traces gain at least 5\\%%' % ())
holds('nine focus traces', len(focus) == 9)
kept = {p: {t: 100 * (run[p][t]['ipc'] - nopf[t]['ipc']) / (run['oracle'][t]['ipc'] - nopf[t]['ipc']) for t in focus} for p in REAL}
for t in focus:
    check(r'%s & %.1f\%% & %.1f\%% & %.0f\%% & %.0f\%% & %.0f\%%\\', t.replace('_', r'\_'), 100 * (run['stride16'][t]['ipc'] / nopf[t]['ipc'] - 1), og[t], *(kept[p][t] for p in REAL))
check(r'Mean & & & %.0f\%% & %.0f\%% & %.0f\%%\\', *(st.mean(kept[p].values()) for p in REAL))
means = [st.mean(kept[p].values()) for p in REAL]
order = sorted(focus)
width = [hi - lo for lo, hi in (boot([kept[p][t] for t in order], st.mean) for p in REAL)]
check(r'The predictors keep %.0f\%% to %.0f\%% of the oracle' % (min(means), max(means)) + "'s gain on average, but the intervals of these means are %.0f to %.0f points wide" % (min(width), max(width)))
holds('RUNLTS keeps more than TAGE-SC-L on eight of the nine', sum(kept['runlts'][t] > kept['tage'][t] for t in focus) == 8)
w = {k: run[k]['web_21'] for k in ('tourn', 'oracle')}
check(r'On web\_21 the tournament predictor beats the oracle, because its shorter walks bring in fewer useless blocks' % ())
holds('web_21: the tournament predictor is ahead with shorter walks, about as many useful blocks and fewer useless ones', kept['tourn']['web_21'] > 100 and run['tourn']['web_21']['depth'] < run['oracle']['web_21']['depth'])
holds('web_21: about as many useful and fewer useless blocks with the tournament predictor', abs(w['tourn']['useful'] / w['oracle']['useful'] - 1) < .1 and w['tourn']['useless'] < w['oracle']['useless'],
      f"useful {w['tourn']['useful']:.0f} and {w['oracle']['useful']:.0f}, useless {w['tourn']['useless']:.0f} and {w['oracle']['useless']:.0f}")

print('== Accuracy, walks and prefetches')
acc = {p: 100 * st.mean(run[p][t]['correct'] / run[p][t]['checked'] for t in T) for p in REAL}
dep = {p: st.mean(run[p][t]['depth'] for t in T) for p in REAL + ('oracle',)}
check(r'the tournament predictor is right %.1f\%% of the time, TAGE-SC-L %.1f\%% and RUNLTS %.1f\%%', *(acc[p] for p in REAL))
fewer = 100 * (1 - (100 - acc['runlts']) / (100 - acc['tourn']))
check(r'so RUNLTS makes %.0f\%% fewer mispredictions than the tournament predictor', fewer)
check(r'RUNLTS makes %.0f\%% fewer mispredictions on the lookahead path than the tournament predictor', fewer)
check(r'An average walk crosses %.1f branches with the tournament predictor, %.1f with TAGE-SC-L and %.1f with RUNLTS, against %.1f with the oracle', *(dep[p] for p in REAL + ('oracle',)))
conf = [100 * st.mean(run[p][t]['stop_conf'] / run[p][t]['walks'] for t in T) for p in REAL]
holds('more than 80% of the real walks end on confidence', min(conf) > 80, ' '.join(f'{x:.1f}' for x in conf))
check(r'By this estimate, plotted in Fig.~\ref{fig:walk}, a predictor needs %.1f\%% accuracy on the walk to go as far as the oracle', 100 * math.exp(math.log(.75) / dep['oracle']))
low = {p: load(S / f'C0.5_{p}') for p in REAL}
marks = {'tourn': ('mark=*', 'mark=o'), 'tage': ('mark=square*', 'mark=square,'), 'runlts': ('mark=triangle*', 'mark=triangle,')}
for p in REAL:
    check('coordinates {(%.1f,%.1f)}', acc[p], dep[p])
    check('coordinates {(%.1f,%.1f)}', 100 * st.mean(low[p][t]['correct'] / low[p][t]['checked'] for t in T), st.mean(low[p][t]['depth'] for t in T))
check('{%.1f};', dep['oracle'])
kilo = sum(nopf[t]['insts'] for t in T) / 1000
tot = {k: {f: sum(run[k][t][f] for t in T) for f in ('cand', 'filtered', 'recent', 'issued', 'pfmiss', 'useful', 'late', 'miss')} for k in REAL + ('oracle',)}
cols = REAL + ('oracle',)
check(r'Candidates & %.0f & %.0f & %.0f & %.0f\\', *(tot[k]['cand'] / kilo for k in cols))
check(r'After the filter & %.1f & %.1f & %.1f & %.1f\\', *((tot[k]['cand'] - tot[k]['filtered']) / kilo for k in cols))
check(r'Sent to the L1D & %.2f & %.2f & %.2f & %.2f\\', *(tot[k]['issued'] / kilo for k in cols))
check(r'Block not yet in the L1D & %.2f & %.2f & %.2f & %.2f\\', *(tot[k]['pfmiss'] / kilo for k in cols))
check(r'Used by the program & %.2f & %.2f & %.2f & %.2f\\', *(tot[k]['useful'] / kilo for k in cols))
base = sum(nopf[t]['miss'] for t in T)
check(r'L1D misses removed & %.1f\%% & %.1f\%% & %.1f\%% & %.1f\%%\\', *(100 * (1 - tot[k]['miss'] / base) for k in cols))
check(r'RUNLTS creates %.0f\%% more of them than the tournament predictor', 100 * (tot['runlts']['cand'] / tot['tourn']['cand'] - 1))
useful = 100 * (tot['runlts']['useful'] / tot['tourn']['useful'] - 1)
check(r'In the end RUNLTS gets %.0f\%% more useful prefetches', useful)
check(r'this gives B-Fetch only %.0f\%% more useful prefetches', useful)
drop = [100 * tot[k]['filtered'] / tot[k]['cand'] for k in cols]
holds('the filter drops about 80%, about four out of five', all(78 < x < 83 for x in drop), ' '.join(f'{x:.1f}' for x in drop))
repeat = [100 * tot[k]['recent'] / (tot[k]['cand'] - tot[k]['filtered']) for k in cols]
holds('of the rest, more than 90% repeat a recent prefetch', min(repeat) > 90, ' '.join(f'{x:.1f}' for x in repeat))
check(r'The oracle has %.1f times the candidates of the tournament predictor but only %.1f times the useful prefetches',
      tot['oracle']['cand'] / tot['tourn']['cand'], tot['oracle']['useful'] / tot['tourn']['useful'])
right = {k: 100 * st.median(run[k][t]['prim_same'] / run[k][t]['prim'] for t in T) for k in cols}
check(r'On the median trace, only %.0f\%% of the oracle' % right['oracle'] + "'s addresses fall in the cache block that the load then uses")
check(r'With the short walks of the tournament predictor the share is %.0f\%%', right['tourn'])
holds('most addresses are wrong on the median trace with every predictor', all(x < 50 for x in right.values()))

print('== Register values on the walk')
SHADOW = re.compile(r'^Shadow core predictor at depth (\d+-\d+) : (\d+) checked, (\d+) correct', re.M)
BINS = [['0-0'], ['1-1', '2-2', '3-3'], ['4-7'], ['8-15'], ['16-31'], ['1-1', '2-2', '3-3', '4-7', '8-15', '16-31']]
rate, wrong = {}, {}
for name, d in {'TAGE-SC-L': 'shadow_tage', 'RUNLTS, old values': 'shadow_runlts', 'RUNLTS, projected': 'shadow_runlts_rbias',
                'RUNLTS, ignored': 'pilot/clear', 'RUNLTS, true': 'shadow_runlts_true'}.items():
    n, x, files = {}, {}, sorted((R / d).rglob('*.log'))
    assert len(files) == 105, d
    for f in files:
        for b, c, r in SHADOW.findall(f.read_text(errors='replace')):
            n[b] = n.get(b, 0) + int(c)
            x[b] = x.get(b, 0) + int(c) - int(r)
    wrong[name] = [sum(x[b] for b in bs) for bs in BINS]
    rate[name] = [1000 * sum(x[b] for b in bs) / sum(n[b] for b in bs) for bs in BINS]
    check(name.replace('%', '%%') + r' & %.1f & %.1f & %.1f & %.1f & %.1f & %.1f\\', *rate[name])
a, b = wrong['RUNLTS, old values'], wrong['TAGE-SC-L']
check(r'RUNLTS makes %.0f\%% fewer mispredictions than TAGE-SC-L on the first branch of a walk but only %.0f\%% fewer after 16 branches', 100 * (1 - a[0] / b[0]), 100 * (1 - a[4] / b[4]))
check(r'Ignoring old values works best and removes %.1f\%% of the mispredictions after the first branch', 100 * (1 - wrong['RUNLTS, ignored'][5] / a[5]))
holds('true values do not help after the first branch', wrong['RUNLTS, true'][5] > a[5])
VIEW = re.compile(r'^Core view of trusted registers written (\S+) branches ago : (\d+) unavailable, (\d+) current, (\d+) older', re.M)
view, files = [0, 0], sorted((R / 'pilot/core_view').rglob('*.log'))
for f in files:
    for when, none, now, old in VIEW.findall(f.read_text(errors='replace')):
        if when in ('0', '1', '2', '3', '4-7', '8-15'):
            view[0] += int(now)
            view[1] += int(none) + int(now) + int(old)
check(r'On the %d traces where we counted this, the core had the current value of a register written at most 15 branches earlier in only %.1f\%% of the cases', len(files), 100 * view[0] / view[1])
drive = {k: gain(load(R / d), run['runlts']) for k, d in {'projected': 'runlts_rbias', 'ignored': 'pilot/drive-clear', 'true': 'pilot/drive-true'}.items()}
holds('no setting makes B-Fetch faster', all(x < 0 for x in drive.values()), ' '.join(f'{k} {x:+.2f}%' for k, x in drive.items()))

print('== Sensitivity')
names = {'tourn': 'tourn', 'tage': 'tage', 'runlts': 'runlts', 'oracle': 'oracle'}


def sweep(setting, who):
    ref = load(S / f'{setting}_nopf') if setting.startswith('W') else nopf
    return {k: gain(load(S / f'{setting}_{names[k]}'), ref) for k in who}, ref


rows = {'main': {k: g[k] for k in cols}}
for label, setting, who in (('Confidence threshold 0.5', 'C0.5', REAL), ('Confidence threshold 0.9', 'C0.9', REAL), ('BrTC 256, MHT 128', 'T256', cols),
                            ('Memory, 10 cycles per block', 'W10', cols), ('Memory, 20 cycles per block', 'W20', cols)):
    v, ref = sweep(setting, who)
    rows[setting] = v
    if len(who) == 3:
        check(label + r' & %.2f\%% & %.2f\%% & %.2f\%% & \\', *(v[k] for k in who))
    else:
        check(label + r' & %.2f\%% & %.2f\%% & %.2f\%% & %.2f\%%\\', *(v[k] for k in who))
check(r'Main setup & %.2f\%% & %.2f\%% & %.2f\%% & %.2f\%%\\', *(g[k] for k in cols))
check(r'Retry 1 in 64 & & %.2f\%% & & %.2f\%%\\', g['tage64'], g['oracle64'])
check(r'Projected addresses & & %.2f\%% & & %.2f\%%\\', g['tageproj'], g['oracleproj'])
spread = max(max(v[p] for p in REAL) - min(v[p] for p in REAL) for v in rows.values())
check('the three real predictors stay within %.2f points of each other in every row', spread)
rise = [rows['C0.5'][p] - g[p] for p in REAL]
check('the gains rise by %.1f to %.1f points', min(rise), max(rise))
longer = [st.mean(low[p][t]['depth'] for t in T) / dep[p] for p in REAL]
holds('walks about twice as long at a threshold of 0.5', all(1.9 < x < 2.1 for x in longer), ' '.join(f'{x:.2f}' for x in longer))
check('The paper\'s small tables cost the oracle %.1f points but hardly matter to the real predictors', g['oracle'] - rows['T256']['oracle'])
holds('the small tables change the real predictors by less than 0.1 points', all(abs(rows['T256'][p] - g[p]) < .1 for p in REAL))
t256 = load(S / 'T256_oracle')
check(r'%.0f\%% of the oracle' % (100 * st.mean(t256[t]['stop_brtc'] / t256[t]['walks'] for t in T)) + "'s walks end because the BrTC has no entry for the next block")
w20 = load(S / 'W20_nopf')
slower = {k: crossing(load(S / f'W20_{k}'), w20)[1] for k in cols}
check(r'%d to %d traces become more than 1\%% slower with a real predictor and %d with the oracle', min(slower[p] for p in REAL), max(slower[p] for p in REAL), slower['oracle'])
slow16 = load(D / 'stride_reach/all_d16_W20')
check(r'Stride 2 ahead gains %.2f\%% there and stride 16 ahead %.2f\%%, still with no trace more than 1\%% slower', gain(load(S / 'W20_stride'), w20), gain(slow16, w20))
holds('stride 16 ahead slows no trace by more than 1% with slow memory', set(slow16) == set(T) and crossing(slow16, w20)[1] == 0)
lead = {k: paired(slow16, load(S / f'W20_{k}')) for k in cols}
holds('stride 16 ahead leads B-Fetch with every predictor there, intervals above zero', all(x[1] > 0 for x in lead.values()), ' '.join(f'{k} {x[0]:.2f}% ({x[1]:.2f} to {x[2]:.2f})' for k, x in lead.items()))
cn = load(CON / 'nopf')
holds('conservative loads cost the core more than half of its IPC', gm(cn[t]['ipc'] / nopf[t]['ipc'] for t in T) < .5, f"{gm(cn[t]['ipc'] / nopf[t]['ipc'] for t in T):.3f}")
check(r'TAGE-SC-L, RUNLTS and the oracle gain %.2f\%%, %.2f\%% and %.2f\%%', *(gain(load(CON / k), cn) for k in ('bf_tage', 'bf_runlts', 'bf_oracle')))

print('== Two additions to B-Fetch')
holds('retry adds more than one point with either predictor', g['oracle64'] - g['oracle'] > 1 and g['tage64'] - g['tage'] > 1)
ro, rt = paired(run['oracle64'], run['oracle']), paired(run['tage64'], run['tage'])
holds('both retry intervals include zero', ro[1] < 0 < ro[2] and rt[1] < 0 < rt[2], f'{ro[1]:.2f} to {ro[2]:.2f}, {rt[1]:.2f} to {rt[2]:.2f}')
check(r'retry also makes %d traces more than 1\%% slower with the oracle and %d with TAGE-SC-L', crossing(run['oracle64'])[1], crossing(run['tage64'])[1])
loss = [100 * (1 - run[k]['infra_2']['ipc'] / nopf['infra_2']['ipc']) for k in ('oracle64', 'tage64')]
check(r'The worst, infra\_2, loses %.0f\%% and %.0f\%%', *loss)
holds('infra_2 is the worst trace with retry in both', all(min(T, key=lambda t: run[k][t]['ipc'] / nopf[t]['ipc']) == 'infra_2' for k in ('oracle64', 'tage64')))
po, pt = paired(run['oracleproj'], run['oracle']), paired(run['tageproj'], run['tage'])
check(r'This adds %.2f\%% with the oracle and %.2f\%% with TAGE-SC-L', po[0], pt[0])
holds('both intervals stay above zero', po[1] > 0 and pt[1] > 0, f'{po[1]:.2f} to {po[2]:.2f}, {pt[1]:.2f} to {pt[2]:.2f}')
holds('no trace more than 1% slower with projected addresses', crossing(run['oracleproj'])[1] == crossing(run['tageproj'])[1] == 0)
check(r'Going from the tournament predictor to RUNLTS adds only %.2f\%%', paired(run['runlts'], run['tourn'])[0])

print('== Lessons and limits, with the logs of the original timing model')
old = load(H / 'round1/nopf')
five = {p: load(H / 'main_v5' / f'bf_{p}') for p in cols}
og5 = gain(five['oracle'], old)
check(r'On the original simulator the oracle gained %.2f\%% and stride %.2f\%%. After our corrections they gain %.2f\%% and %.2f\%%', og5, gain(load(H / 'round1/stride'), old), g['oracle'], g['stride'])
before, after = [100 * gain(five[p], old) / og5 for p in REAL], [100 * g[p] / g['oracle'] for p in REAL]
check(r'the three predictors kept %.0f\%% to %.0f\%% of the oracle' % (min(before), max(before)) + r"'s gain before and keep %.0f\%% to %.0f\%% now" % (min(after), max(after)))


def deep(d):
    out = {}
    for f in sorted(d.rglob('*.log')):
        for b, c, r in SHADOW.findall(f.read_text(errors='replace')):
            if b == '16-31':
                out[f.stem.replace('_trace', '')] = int(c) - int(r)
    return out


start, true = deep(H / 'shadow_v5/runlts'), deep(H / 'shadow_v5/runlts_fresh')
start = {t: start[t] for t in true}
saved = {t: start[t] - true[t] for t in true}
check(r'An early gain of %.0f\%% on the original simulator came almost entirely from one trace, fp\_8', 100 * sum(saved.values()) / sum(start.values()))
holds('fp_8 holds more than 90% of it', saved['fp_8'] / sum(saved.values()) > .9, f"{len(true)} traces, {100 * saved['fp_8'] / sum(saved.values()):.0f}%")
check(r'which raises the misprediction rate of TAGE-SC-L from %.2f to %.2f per 1000 instructions', st.mean(five['tage'][t]['mpki'] for t in T), st.mean(run['tage'][t]['mpki'] for t in T))
acc5 = [100 * st.mean(five[p][t]['correct'] / five[p][t]['checked'] for t in T) for p in REAL]
holds('on the original simulator all three are right on at least 95%', min(acc5) >= 95, ' '.join(f'{x:.2f}' for x in acc5))

print('== Style: no em dash, semicolon or parenthesis in the prose')
body = TEX.read_text(encoding='utf-8')
body = body[body.index(r'\begin{abstract}'):body.index(r'\bibliographystyle')]
body = re.sub(r'\\begin\{(tikzpicture|tabular)\}.*?\\end\{\1\}', '', body, flags=re.S)
hits = re.findall(r'.{20}(?:---|\u2014|;|\(|\)).{20}', body)
holds('prose has none of them', not hits, hits)

print(f'\n{bad} problems' if bad else '\nEvery number matches the logs.')
sys.exit(bad > 0)
