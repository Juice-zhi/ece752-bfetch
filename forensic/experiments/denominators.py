"""Inspect two claims whose denominator changes with scoring convention or dataset."""
import re
import statistics
from pathlib import Path

def number(label, text):
    return int(re.search(r"^" + re.escape(label) + r" :(\d+)$", text, re.M)[1])

dd = {k: [] for k in ("same_pc", "same_pc_n", "any_load", "any_load_n")}
for path in sorted(Path("results/main_v5/bf_oracle").glob("*/*.log")):
    data = path.read_text()
    for key, label in (("same_pc", "  same block as that load's real address"),
                       ("same_pc_n","Primary candidates on true path whose load executes in that block"),
                       ("any_load","Candidates on true path with correct address"),
                       ("any_load_n","Candidates on true path")):
        dd[key].append(number(label, data))
for label in ("same_pc", "any_load"):
    num, den = dd[label], dd[label + "_n"]
    print(f"{label}: mean of {len(num)} per-trace rates={statistics.mean(n/d for n,d in zip(num,den)):.6%}"
          f", pooled {sum(num)} / {sum(den)} = {sum(num)/sum(den):.6%}")
for depth in ("0-0", "16-31"):
    counts = {}
    for arm in ("runlts_v4", "runlts_fresh"):
        folder = Path("results/shadow") / arm
        counts[arm] = {}
        for path in folder.glob("*/*.log"):
            data = path.read_text()
            assert "BFETCH_PROBE_PERIOD = 64" in data
            n,c = map(int, re.search(rf"^Shadow core predictor at depth {depth} : (\d+) checked, (\d+) correct$",data,re.M).groups())
            counts[arm][path.stem] = (n,n-c)
    a,b = counts.values()
    assert a.keys() == b.keys() and len(a) == 26
    nmatch = sum(a[k][0] == b[k][0] for k in a)
    m1,m2 = sum(x[1] for x in a.values()),sum(x[1] for x in b.values())
    print(f"v4 p64 {depth}: {nmatch}/26 equal checked counts, {m1} start-value vs {m2} true-value misses ({100*(1-m2/m1):+.4f}% fewer)")
