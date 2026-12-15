"""Stride 16 strides ahead with one L3 block from main memory every 20 cycles, against the stored runs.

python stride_slow_memory.py <logs/stride_reach> <results>
"""
import math, random, re, sys
from pathlib import Path
O = Path(sys.argv[1]); R = Path(sys.argv[2])
NUM = r'\s*([\d.]+)'


def log(p):
    s = p.read_text(errors='replace')
    i = float(re.search(r'^instructions = (\d+)', s, re.M).group(1)) if re.search(r'^instructions = (\d+)', s, re.M) else None
    c = re.search(r'^cycles\s*=\s*(\d+)', s, re.M)
    ipc = re.search(r'^IPC\s*=\s*([\d.]+)', s, re.M)
    return s, i, float(c.group(1)) if c else None, float(ipc.group(1)) if ipc else None


def load(d):
    out = {}
    for p in sorted(Path(d).rglob('*.log')):
        s, i, c, ipc = log(p)
        if i and c:
            out[p.stem.replace('_trace', '')] = (i, c, i / c)
        elif ipc:
            out[p.stem.replace('_trace', '')] = (i, c, ipc)
    return out


gm = lambda xs: math.exp(sum(map(math.log, xs)) / len(xs))


def interval(ratios, n=10000, seed=1):
    rng = random.Random(seed); logs = [math.log(x) for x in ratios]
    m = sorted(sum(rng.choices(logs, k=len(logs))) / len(logs) for _ in range(n))
    return math.exp(m[int(0.025 * n)]), math.exp(m[int(0.975 * n) - 1])


BIG = ('infra_5', 'infra_8', 'int_22')
for w in ('W20',):
    base = load(R / f'sens_corrected/{w}_nopf')
    T = sorted(base); small = [t for t in T if t not in BIG]
    v = {'stride16': load(O / f'all_d16_{w}')}
    v |= {k: load(R / f'sens_corrected/{w}_{k}') for k in ('stride', 'tourn', 'tage', 'runlts', 'oracle')}
    print(w, 'traces', len(T), {k: len(x) for k, x in v.items()})
    assert all(set(x) == set(T) for x in v.values())
    print('instruction counts equal to the baseline:', all(x[t][0] == base[t][0] for x in v.values() for t in T))
    for k, x in v.items():
        r = {t: x[t][2] / base[t][2] for t in T}
        worst = min(r, key=r.get)
        print(f'{k:9s} gain {100*(gm(list(r.values()))-1):6.2f}%  without the three {100*(gm([r[t] for t in small])-1):6.2f}%  >1% faster {sum(y>1.01 for y in r.values()):3d}  >1% slower {sum(y<.99 for y in r.values()):3d}  worst {worst} {100*(r[worst]-1):.1f}%  big three', ' '.join(f'{100*(r[t]-1):.1f}' for t in BIG))
    for k in ('stride', 'tourn', 'tage', 'runlts', 'oracle'):
        q = [v['stride16'][t][2] / v[k][t][2] for t in T]; lo, hi = interval(q)
        print(f'stride16 against {k:7s} {100*(gm(q)-1):+.2f}%  interval {100*(lo-1):+.2f}% to {100*(hi-1):+.2f}%  faster by >1% on {sum(y>1.01 for y in q)}, slower by >1% on {sum(y<.99 for y in q)}')
    r = sorted(((v['stride16'][t][2] / base[t][2] - 1) * 100, t) for t in T)
    print('worst ten', ' '.join(f'{t} {x:.1f}' for x, t in r[:10])); print('best ten', ' '.join(f'{t} {x:.1f}' for x, t in r[::-1][:10]))
