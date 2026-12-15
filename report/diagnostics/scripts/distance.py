import re, sys
from collections import Counter
from pathlib import Path
step = {'infra_8': -48, 'infra_5': -48, 'int_22': -32}
for f in sorted(Path(sys.argv[1]).glob('dist.*.log')):
    _, t, mode = f.stem.split('.'); c = Counter()
    for pc, d, n in re.findall(r'^DIAGDIST (\w+) (-?\d+) (\d+)', f.read_text(errors='replace'), re.M): c[int(d)] += int(n)
    tot = sum(c.values())
    if not tot: print(f.name, 'no data'); continue
    cum = 0; q = {}
    for d in sorted(c, reverse=True):
        cum += c[d]
        for p in (.25, .5, .75):
            if p not in q and cum >= p*tot: q[p] = d
    s = abs(step[t])
    print('%-8s %-6s queued %7d  blocks from the newest value: quartiles %s = about %s nodes; most common %s' % (t, mode, tot, [q[p] for p in (.25,.5,.75)], [round(abs(q[p])*64/s, 1) for p in (.25,.5,.75)], [(d, '%.0f%%' % (100*n/tot)) for d, n in c.most_common(7)]))
