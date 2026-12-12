"""Summarize the study on the corrected simulator (scripts/run_corrected.sh) next to historical v5.

Usage: python3 scripts/corrected_summary.py [results/corrected]
kept = (IPC with a real lookahead predictor - IPC without prefetching) /
       (IPC with the oracle - IPC without prefetching), on traces where the oracle gains >= 5%.
"""
import math
import random
import re
import statistics as st
import sys
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else 'results/corrected')
PREDICTORS = ('bf_tourn', 'bf_tage', 'bf_runlts')
NAMES = {'bf_tourn': 'tournament', 'bf_tage': 'TAGE-SC-L', 'bf_runlts': 'RUNLTS'}
PAT = {
    'ipc': re.compile(r'^IPC\s*=\s*([\d.]+)', re.M),
    'depth': re.compile(r'^Avg lookahead depth :([\d.]+)', re.M),
    'checked': re.compile(r'^Lookahead cond predictions checked :(\d+)', re.M),
    'correct': re.compile(r'^Lookahead cond predictions correct :(\d+)', re.M),
    'mpki': re.compile(r'^CondDirect\s+\d+\s+\d+\s+[\d.]+%\s+([\d.]+)', re.M),
}


def load(d, key='ipc'):
    out = {}
    for p in Path(d).rglob('*.log'):
        text = p.read_text(errors='replace')
        if key == 'acc':
            a, b = PAT['checked'].search(text), PAT['correct'].search(text)
            if a and b and int(a.group(1)):
                out[p.stem] = int(b.group(1)) / int(a.group(1))
            continue
        m = PAT[key].search(text)
        if m:
            out[p.stem] = float(m.group(1))
    return out


def gm(xs):
    return math.exp(sum(map(math.log, xs)) / len(xs)) if xs else float('nan')


def short(t):
    return t.replace('_trace', '')


def boot(rows, stat, n=10000, seed=1):
    rng = random.Random(seed)
    vals = sorted(stat([rng.choice(rows) for _ in rows]) for _ in range(n))
    return vals[int(0.025 * n)], vals[int(0.975 * n) - 1]


def kept(cfg, nopf, orc, traces):
    return {t: (cfg[t] - nopf[t]) / (orc[t] - nopf[t]) for t in traces if t in cfg}


def report_policy(pol):
    d = ROOT / pol
    if not d.exists():
        return None
    nopf = load(d / 'nopf')
    cfgs = {c.name: load(c) for c in sorted(d.iterdir()) if c.is_dir() and c.name != 'nopf'}
    print(f'\n== {pol}: {len(nopf)} traces with no-prefetch results')
    for c, v in cfgs.items():
        common = sorted(t for t in v if t in nopf)
        if common:
            r = [v[t] / nopf[t] for t in common]
            print(f'  {c:12s} {len(common):3d} traces  geomean {100 * (gm(r) - 1):+6.2f}%  '
                  f'slower>1% on {sum(x < 0.99 for x in r):3d}  faster>1% on {sum(x > 1.01 for x in r):3d}')
    orc = cfgs.get('bf_oracle', {})
    gain = {t: orc[t] / nopf[t] - 1 for t in orc if t in nopf}
    foc = sorted(t for t, g in gain.items() if g >= 0.05)
    print(f'  focus set, oracle gain >= 5%: {len(foc)} traces')
    ks = {p: kept(cfgs[p], nopf, orc, foc) for p in PREDICTORS if p in cfgs}
    acc = {p: load(d / p, 'acc') for p in PREDICTORS if p in cfgs}
    depth = {p: load(d / p, 'depth') for p in PREDICTORS + ('bf_oracle',) if p in cfgs}
    print('    trace          oracle gain  ' + '  '.join(f'{NAMES[p]:>10s}' for p in ks))
    for t in foc:
        print(f'    {short(t):14s} {100 * gain[t]:9.1f}%  ' +
              '  '.join(f'{100 * ks[p][t]:9.0f}%' if t in ks[p] else f'{"-":>10s}' for p in ks))
    for p, k in ks.items():
        have = [t for t in foc if t in k]
        if len(have) >= 2:
            lo, hi = boot([k[t] for t in have], st.mean)
            a = [acc[p][t] for t in have if t in acc[p]]
            dp = [depth[p][t] for t in have if t in depth[p]]
            print(f'  kept, {NAMES[p]:10s} on {len(have)}: mean {100 * st.mean(k[t] for t in have):3.0f}% '
                  f'(95% bootstrap {100 * lo:.0f} to {100 * hi:.0f}), median {100 * st.median(k[t] for t in have):3.0f}%, '
                  f'walk accuracy {100 * st.mean(a):.1f}%, depth {st.mean(dp):.1f}')
            mid = [t for t in have if gain[t] < 0.5]
            if len(mid) >= 2 and len(mid) < len(have):
                print(f'        without the {len(have) - len(mid)} traces above 50% oracle gain, on {len(mid)}: '
                      f'mean {100 * st.mean(k[t] for t in mid):3.0f}%, median {100 * st.median(k[t] for t in mid):3.0f}%')
    big = sorted(t for t in foc if gain[t] >= 0.5)
    for p in PREDICTORS:
        if p in cfgs:
            for label, keep in (('', lambda t: True), (f' without {", ".join(map(short, big))}', lambda t: t not in big)):
                if label and not big:
                    continue
                common = [t for t in cfgs[p] if t in orc and t in nopf and keep(t)]
                if common:
                    go = gm([orc[t] / nopf[t] for t in common])
                    gp = gm([cfgs[p][t] / nopf[t] for t in common])
                    print(f'  geomean over {len(common)} traces{label}: oracle {100 * (go - 1):+.2f}%, {NAMES[p]} {100 * (gp - 1):+.2f}%, '
                          f'share of the oracle gain {100 * (gp - 1) / (go - 1):.0f}%')
    print('  average lookahead depth on the focus set: ' + ', '.join(
        f'{c} {st.mean(depth[c][t] for t in foc if t in depth[c]):.1f}' for c in depth if any(t in depth[c] for t in foc)))
    if 'bf_tage' in cfgs and 'bf_runlts' in cfgs:
        common = sorted(t for t in cfgs['bf_tage'] if t in cfgs['bf_runlts'])
        r = [cfgs['bf_runlts'][t] / cfgs['bf_tage'][t] for t in common]
        lo, hi = boot(r, gm)
        ranked = sorted(zip(r, common))
        print(f'  RUNLTS over TAGE-SC-L IPC, {len(common)} traces: geomean {100 * (gm(r) - 1):+.2f}% '
              f'(95% bootstrap {100 * (lo - 1):+.2f} to {100 * (hi - 1):+.2f}), faster>0.5% on {sum(x > 1.005 for x in r)}, '
              f'slower>0.5% on {sum(x < 0.995 for x in r)}; extremes ' +
              ', '.join(f'{short(t)} {100 * (x - 1):+.1f}%' for x, t in ranked[:2] + ranked[-3:]))
    if 'bf_tage' in ks and 'bf_runlts' in ks:
        both = [t for t in foc if t in ks['bf_tage'] and t in ks['bf_runlts']]
        if len(both) >= 2:
            diff = [ks['bf_runlts'][t] - ks['bf_tage'][t] for t in both]
            lo, hi = boot(diff, st.mean)
            print(f'  RUNLTS minus TAGE-SC-L kept: mean {100 * st.mean(diff):+.1f} points (95% bootstrap {100 * lo:+.1f} to {100 * hi:+.1f}), '
                  f'RUNLTS higher on {sum(x > 0 for x in diff)} of {len(diff)}')
    for a, b in (('oracle_p64', 'bf_oracle'), ('tage_p64', 'bf_tage'), ('oracle_proj', 'bf_oracle'), ('tage_proj', 'bf_tage')):
        if a in cfgs and b in cfgs:
            common = [t for t in cfgs[a] if t in cfgs[b]]
            if common:
                r = [cfgs[a][t] / cfgs[b][t] for t in common]
                rf = [cfgs[a][t] / cfgs[b][t] for t in foc if t in cfgs[a] and t in cfgs[b]]
                print(f'  {a} vs {b}: {len(common)} traces, geomean {100 * (gm(r) - 1):+.2f}%, '
                      f'better>1% on {sum(x > 1.01 for x in r)}, worse>1% on {sum(x < 0.99 for x in r)}; '
                      f'focus geomean {100 * (gm(rf) - 1):+.2f}%')
    return dict(nopf=nopf, cfgs=cfgs, foc=foc, gain=gain, ks=ks)


ideal = report_policy('ideal_disjoint')
cons = report_policy('conservative')
if ideal and cons:
    common = [t for t in cons['nopf'] if t in ideal['nopf']]
    r = [cons['nopf'][t] / ideal['nopf'][t] for t in common]
    print(f'\n== conservative versus ideal_disjoint, no prefetching: {len(common)} traces, '
          f'geomean IPC ratio {gm(r):.3f}, min {min(r):.3f}, max {max(r):.3f}')

# Historical v5 on the old timing model
H = Path('results')
hist = {'nopf': load(H / 'round1/nopf'), 'bf_oracle': load(H / 'main_v5/bf_oracle')}
for p in PREDICTORS:
    hist[p] = load(H / 'main_v5' / p)
if ideal and hist['nopf']:
    common = [t for t in ideal['nopf'] if t in hist['nopf']]
    r = [ideal['nopf'][t] / hist['nopf'][t] for t in common]
    print(f'\n== corrected ideal_disjoint versus historical model, no prefetching: {len(common)} traces, '
          f'geomean IPC ratio {gm(r):.4f}, per trace {min(r):.3f} to {max(r):.3f}, within 1% on {sum(abs(x - 1) <= 0.01 for x in r)}')
    hg = {t: hist['bf_oracle'][t] / hist['nopf'][t] - 1 for t in hist['bf_oracle'] if t in hist['nopf']}
    hfoc = sorted(t for t, g in hg.items() if g >= 0.05)
    print(f'  historical v5 focus set: {", ".join(f"{short(t)} {100 * hg[t]:.1f}%" for t in hfoc)}')
    print(f'  corrected focus set:     {", ".join(f"{short(t)} {100 * ideal["gain"][t]:.1f}%" for t in ideal["foc"])}')
    for p in PREDICTORS:
        hk = kept(hist[p], hist['nopf'], hist['bf_oracle'], hfoc)
        ck = kept(ideal['cfgs'].get(p, {}), ideal['nopf'], ideal['cfgs']['bf_oracle'], [t for t in hfoc if t in ideal['cfgs']['bf_oracle']])
        if hk and ck:
            print(f'  {NAMES[p]:10s} kept on the v5 focus set: v5 {100 * st.mean(hk.values()):.0f}%, corrected {100 * st.mean(ck.values()):.0f}% '
                  f'(corrected oracle gains there: {", ".join(f"{100 * ideal["gain"][t]:.1f}%" for t in hfoc if t in ideal["gain"])})')
        ha, ca = load(H / 'main_v5' / p, 'acc'), load(ROOT / 'ideal_disjoint' / p, 'acc')
        hd, cd = load(H / 'main_v5' / p, 'depth'), load(ROOT / 'ideal_disjoint' / p, 'depth')
        both = [t for t in hfoc if t in ha and t in ca]
        if both:
            print(f'  {NAMES[p]:10s} on the v5 focus set: walk accuracy v5 {100 * st.mean(ha[t] for t in both):.1f}%, corrected {100 * st.mean(ca[t] for t in both):.1f}%; '
                  f'depth v5 {st.mean(hd[t] for t in both):.1f}, corrected {st.mean(cd[t] for t in both):.1f}')
        allb = [t for t in ha if t in ca]
        if allb:
            print(f'  {NAMES[p]:10s} on all {len(allb)} traces: walk accuracy v5 {100 * st.mean(ha[t] for t in allb):.2f}%, corrected {100 * st.mean(ca[t] for t in allb):.2f}%')
    hgo = gm([hist['bf_oracle'][t] / hist['nopf'][t] for t in hist['bf_oracle'] if t in hist['nopf']])
    for p in PREDICTORS:
        common = [t for t in hist[p] if t in hist['nopf']]
        if common:
            g = gm([hist[p][t] / hist['nopf'][t] for t in common])
            print(f'  v5 geomean over {len(common)} traces: oracle {100 * (hgo - 1):+.2f}%, {NAMES[p]} {100 * (g - 1):+.2f}%, '
                  f'share of the oracle gain {100 * (g - 1) / (hgo - 1):.0f}%')
    # Fetch-time conditional MPKI of the core predictor. Under resolved-prefix history it depends on timing,
    # so the corrected values come from the B-Fetch runs of each build. No-prefetch TAGE-SC-L is printed too.
    for name, h, c in (('TAGE-SC-L', 'round1/nopf', 'ideal_disjoint/bf_tage'), ('TAGE-SC-L no prefetching', 'round1/nopf', 'ideal_disjoint/nopf'),
                       ('RUNLTS', 'main_v5/runlts_nopf', 'ideal_disjoint/bf_runlts')):
        hm, cm = load(H / h, 'mpki'), load(ROOT / c, 'mpki')
        common = [t for t in cm if t in hm and hm[t] > 0]
        if common:
            print(f'  {name} fetch-time MPKI, mean over {len(common)} traces: historical {st.mean(hm[t] for t in common):.2f}, '
                  f'corrected {st.mean(cm[t] for t in common):.2f}')

# Counters behind the explanations in docs/corrected_study.md
COUNTERS = ('Register values not yet available', 'Prefetch candidates', 'Candidates on true path with correct address',
            'Candidates filtered by per-load filter', 'Prefetches issued', 'Avg lookahead depth')


def counters(path):
    if not path.exists():
        return None
    text = path.read_text(errors='replace')
    out = {}
    for name in COUNTERS:
        m = re.search(rf'^{re.escape(name)} :([\d.]+)', text, re.M)
        out[name] = float(m.group(1)) if m else float('nan')
    l1 = text[text.find('L1$:'):]
    for name in ('pf useful', 'pf late', 'pf useless'):
        m = re.search(rf'{name}\s*=\s*(\d+)', l1)
        out['L1 ' + name] = int(m.group(1)) if m else -1
    m = PAT['ipc'].search(text)
    out['IPC'] = float(m.group(1)) if m else float('nan')
    return out


print('\n== counters')
for label, path in (('infra_8 oracle, v5', H / 'main_v5/bf_oracle/infra/infra_8_trace.log'),
                    ('infra_8 oracle, corrected', ROOT / 'ideal_disjoint/bf_oracle/infra/infra_8_trace.log')):
    c = counters(path)
    if c:
        print(f'  {label}: issued {c["Prefetches issued"]:.0f}, candidates {c["Prefetch candidates"]:.0f}, '
              f'right address {100 * c["Candidates on true path with correct address"] / c["Prefetch candidates"]:.1f}%, '
              f'filtered {100 * c["Candidates filtered by per-load filter"] / c["Prefetch candidates"]:.1f}%, '
              f'register value unavailable {c["Register values not yet available"]:.0f}')
for cfg in ('bf_oracle', 'bf_tourn', 'bf_tage', 'bf_runlts'):
    c = counters(ROOT / 'ideal_disjoint' / cfg / 'web/web_21_trace.log')
    if c:
        print(f'  web_21 {cfg}: IPC {c["IPC"]:.4f}, depth {c["Avg lookahead depth"]:.1f}, issued {c["Prefetches issued"]:.0f}, '
              f'L1 useful {c["L1 pf useful"]}, late {c["L1 pf late"]}, useless {c["L1 pf useless"]}')
if ideal:
    perfd = load(ROOT / 'ideal_disjoint/perfd')
    orc = ideal['cfgs'].get('bf_oracle', {})
    nopf = ideal['nopf']
    over = [t for t in orc if t in perfd and orc[t] > perfd[t]]
    if perfd:
        print(f'  perfect data cache on {len(perfd)} traces: oracle above it on {len(over)} ' +
              ' '.join(f'{short(t)} by {100 * (orc[t] / perfd[t] - 1):.2f}%' for t in over) + '; ' +
              ', '.join(f'{short(t)} oracle {orc[t]:.2f} perfect {perfd[t]:.2f}' for t in sorted(t for t in ideal['foc'] if t in perfd and ideal['gain'][t] >= 0.5)))
        print('  perfect data cache below no prefetching: ' +
              ', '.join(f'{short(t)} {100 * (perfd[t] / nopf[t] - 1):+.2f}%' for t in sorted(perfd) if t in nopf and perfd[t] < nopf[t]))
        sq = re.compile(r'^Number of loads that miss in SQ: \d+ \(([\d.]+)%\)', re.M)
        l1 = re.compile(r'^L1\$:\n\taccesses\s*=\s*(\d+)\n\tmisses\s*=\s*(\d+)', re.M)
        for cfg in ('nopf', 'perfd'):
            text = (ROOT / 'ideal_disjoint' / cfg / 'fp/fp_12_trace.log').read_text(errors='replace')
            a, m = sq.search(text), l1.search(text)
            print(f'  fp_12 {cfg}: loads missing in the store queue {a.group(1)}%, L1 accesses {m.group(1)}, misses {m.group(2)}')
    # Other prefetchers and B-Fetch variants, and the historical model for comparison
    big = sorted(t for t in ideal['foc'] if ideal['gain'][t] >= 0.5)
    hn = hist['nopf']
    for name, cur, old in (('perfect data cache', 'perfd', 'round1/perfd'), ('stride', 'stride', 'round1/stride'),
                           ('B-Fetch oracle', 'bf_oracle', 'main_v5/bf_oracle'), ('B-Fetch TAGE-SC-L', 'bf_tage', 'main_v5/bf_tage')):
        c, h = ideal['cfgs'].get(cur, {}), load(H / old)
        if c and h:
            print(f'  {name}: geomean {100 * (gm([c[t] / nopf[t] for t in nopf]) - 1):+.2f}%, '
                  f'without {", ".join(map(short, big))} {100 * (gm([c[t] / nopf[t] for t in nopf if t not in big]) - 1):+.2f}%, '
                  f'on them {", ".join(f"{short(t)} {100 * (c[t] / nopf[t] - 1):+.1f}%" for t in big)}; '
                  f'historical geomean {100 * (gm([h[t] / hn[t] for t in hn if t in h]) - 1):+.2f}%, '
                  f'on them {", ".join(f"{short(t)} {100 * (h[t] / hn[t] - 1):+.1f}%" for t in big if t in h)}')
    for cfg in ('oracle_p64', 'tage_p64', 'oracle_proj', 'tage_proj'):
        c = ideal['cfgs'].get(cfg, {})
        if c:
            ranked = sorted((c[t] / nopf[t], t) for t in nopf if t in c)
            print(f'  {cfg} versus no prefetching, worst ' + ', '.join(f'{short(t)} {100 * (x - 1):+.1f}%' for x, t in ranked[:3]))
    for run in ('main_v1', 'main_v2'):
        for cfg in ('bf_oracle', 'bf_tage'):
            h = load(H / run / cfg)
            i2 = 'infra_2_trace'
            if i2 in h and i2 in hn:
                print(f'  historical {run} {cfg}, which probed: slower>1% on {sum(h[t] / hn[t] < 0.99 for t in h if t in hn)}, '
                      f'infra_2 {100 * (h[i2] / hn[i2] - 1):+.1f}%')
    for a, b, label in (('oracle_p64', 'tage_p64', 'probe 64'), ('oracle_proj', 'tage_proj', 'projected registers')):
        ca, cb = ideal['cfgs'].get(a, {}), ideal['cfgs'].get(b, {})
        if ca and cb:
            go, gt = gm([ca[t] / nopf[t] for t in nopf]), gm([cb[t] / nopf[t] for t in nopf])
            print(f'  with {label}: TAGE-SC-L keeps {100 * (gt - 1) / (go - 1):.0f}% of the oracle geomean gain')
    for a, b in (('oracle_proj', 'bf_oracle'), ('tage_proj', 'bf_tage')):
        ca, cb = ideal['cfgs'].get(a, {}), ideal['cfgs'].get(b, {})
        if ca and cb:
            ranked = sorted((ca[t] / cb[t], t) for t in cb if t in ca)
            print(f'  {a} versus {b}: worst ' + ', '.join(f'{short(t)} {100 * (x - 1):+.1f}%' for x, t in ranked[:2]) +
                  ', best ' + ', '.join(f'{short(t)} {100 * (x - 1):+.1f}%' for x, t in ranked[-2:]))
if ideal and cons:
    unresolved = re.compile(r'^Loads issued with an unresolved older store = (\d+)', re.M)
    loads = re.compile(r'^Number of loads: (\d+)', re.M)
    worst = min(cons['nopf'], key=lambda t: cons['nopf'][t] / ideal['nopf'][t])
    text = next((ROOT / 'ideal_disjoint/nopf').rglob(worst + '.log')).read_text(errors='replace')
    u, n = unresolved.search(text), loads.search(text)
    print(f'  conservative hurts {short(worst)} most, IPC ratio {cons["nopf"][worst] / ideal["nopf"][worst]:.3f}; under ideal_disjoint '
          f'{100 * int(u.group(1)) / int(n.group(1)):.0f}% of its loads issued with an unresolved older store')
