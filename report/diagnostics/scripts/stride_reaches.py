"""Stride reaches 2, 8, 16 and 32 on all 105 traces, unlimited memory bandwidth.

python stride_reaches.py <logs/stride_reach> <results/corrected/ideal_disjoint>
"""
import math, random, re, sys
from pathlib import Path
O = Path(sys.argv[1]); R = Path(sys.argv[2])


def load(d):
    o = {}
    for p in sorted(Path(d).rglob('*.log')):
        s = p.read_text(errors='replace')
        i = re.search(r'^instructions = (\d+)', s, re.M); c = re.search(r'^cycles\s*=\s*(\d+)', s, re.M)
        if i and c: o[p.stem.replace('_trace', '')] = (int(i.group(1)), int(c.group(1)))
    return o


gm = lambda xs: math.exp(sum(map(math.log, xs)) / len(xs))


def interval(ratios, n=10000, seed=1):
    rng = random.Random(seed); logs = [math.log(x) for x in ratios]
    m = sorted(sum(rng.choices(logs, k=len(logs))) / len(logs) for _ in range(n))
    return math.exp(m[int(.025 * n)]), math.exp(m[int(.975 * n) - 1])


BIG = ('infra_8', 'infra_5', 'int_22')
base = load(R / 'nopf'); T = sorted(base); small = [t for t in T if t not in BIG]
v = {2: load(R / 'stride'), 8: load(O / 'all_d8'), 16: load(O / 'all_d16'), 32: load(O / 'all_d32')}
orc = load(R / 'bf_oracle')
assert all(set(x) == set(T) for x in (*v.values(), orc)) and all(x[t][0] == base[t][0] for x in (*v.values(), orc) for t in T)
sp = lambda x, y, t: y[t][1] / x[t][1]
for d, x in v.items():
    r = {t: sp(x, base, t) for t in T}; w = min(r, key=r.get)
    q = [sp(x, orc, t) for t in T]; lo, hi = interval(q)
    print(f'reach {d:2d}: {100*(gm(list(r.values()))-1):.2f}%  without the three {100*(gm([r[t] for t in small])-1):.2f}%  faster {sum(y>1.01 for y in r.values())} slower {sum(y<.99 for y in r.values())} worst {w} {100*(r[w]-1):.1f}%  big', ' '.join(f'{100*(r[t]-1):.1f}' for t in BIG), f" int_18 {100*(r['int_18']-1):.1f} | against the oracle {100*(gm(q)-1):+.2f}% ({100*(lo-1):+.2f} to {100*(hi-1):+.2f})")
best = {t: max(v, key=lambda d: 1 / v[d][t][1]) for t in T}
print('best reach per trace', {d: sum(b == d for b in best.values()) for d in v})
