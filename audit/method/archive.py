"""Independent reconstruction from archived stdout; no project parser or summary code."""
import csv
from collections import Counter
from math import exp, log
from pathlib import Path
import re
from statistics import median

RESULTS = Path("results")
P = ("nopf", "p0", "p64")

def field(string, pattern):
    matches = re.findall(pattern, string, re.M)
    if len(matches) != 1:
        raise ValueError(f"{pattern}: {len(matches)} matches")
    return matches[0]

def read_log(path):
    text = path.read_text()
    n = int(field(text, r"^instructions\s*= (\d+)$"))
    c = int(field(text, r"^cycles\s*= (\d+)$"))
    ipc = float(field(text, r"^IPC\s*= ([\d.]+)$"))
    assert f"{n/c:.4f}" == f"{ipc:.4f}" and field(text, r"^EOF$") == "EOF"
    assert int(field(text, r"^ Read (\d+) instrs\s*$")) == n
    half_n, half_c = map(int, field(text, r"\(50 Perc instructions\)[^\n]*\n[^\n]+\n\s*(\d+)\s+(\d+)"))
    cfg = dict(re.findall(r"^([A-Za-z_ ]+) = (.+)$", text, re.M))
    assert cfg["PERFECT_BRANCH_PRED"] == "1" and cfg["PERFECT_CACHE"] == "0"
    l1 = field(text, r"^L1\$:\n((?:\t[^\n]+\n)+)")
    pf = int(field(l1, r"^\tpf accesses\s+= (\d+)$"))
    misp = int(field(text, r"^CondDirect\s+\d+\s+(\d+)"))
    l3 = field(text, r"^L3\$:\n((?:\t[^\n]+\n)+)")
    demand_l3 = int(field(l3, r"^\tmisses\s+= (\d+)$"))
    prefetch_l3 = int(field(l3, r"^\tpf misses\s+= (\d+)$"))
    shapes = tuple(field(text, rf"^{label}\$:.+block size.*$") for label in ("I","L1","L2","L3"))
    if cfg.get("BFETCH") == "1":
        assert int(field(text, r"^Prefetches issued :(\d+)$")) == pf
    return dict(n=n, c=c, ipc=ipc, half_n=half_n, half_c=half_c, misp=misp, cfg=cfg, pf=pf,
                l3d=demand_l3, l3p=prefetch_l3, cache_shapes=shapes,
                shadow="Shadow core predictor at depth" in text)

def pct(ratios):
    ratios = list(ratios)
    return 100 * (exp(sum(map(log, ratios)) / len(ratios)) - 1)

def results(directory):
    return {p.relative_to(directory):read_log(p) for p in sorted(directory.glob("*/*.log"))}

def main():
    nopf = results(RESULTS / "round1/nopf")
    p0 = results(RESULTS / "main_v5/bf_oracle")
    p64 = results(RESULTS / "main_v2/bf_oracle")
    direct = {p.name: read_log(p) for p in sorted((RESULTS / "noprobe_test").glob("*.log"))}
    assert len(nopf) == 105 and nopf.keys() == p0.keys() == p64.keys()
    with open("cbp2025/reference_results_training_set.csv") as ref_file:
        official_rows = list(csv.DictReader(ref_file))
    official = {Path(r["Workload"], r["Run"]).with_suffix(".log"): int(r["Instr"])
                for r in official_rows}
    sizes = {Path(r["Workload"], r["Run"]).with_suffix(".log"): float(r["TraceSize"])
             for r in official_rows}
    assert official.keys() == nopf.keys()
    assert all(r["n"] == official[k] for k,r in nopf.items())
    assert len({k.name for k in nopf}) == 105
    db = {k: dict(zip(P, (nopf[k], p0[k], p64[k]))) for k in nopf}
    ranked = sorted(db, key=lambda k: -p64[k]["ipc"]/nopf[k]["ipc"])
    selected = ranked[:16]
    assert {k.name for k in selected} == set(direct)
    for name, keys in (("selected", selected), ("all", ranked)):
        values = [sizes[k] for k in keys]
        print(f"Reference CSV compressed trace sizes ({name}, MiB): min={min(values):.3f} "
              f"median={median(values):.3f} max={max(values):.3f} >32MiB={sum(v>32 for v in values)}")
    table = {Path(r["trace"]).with_suffix(".log"):r for r in csv.DictReader(open("docs/retry/archive.csv"))}
    assert ranked == list(table)
    expected = dict(BFETCH="1", BFETCH_LOOKAHEAD_PREDICTOR="oracle", BFETCH_CONF_THRESHOLD="0.75",
                    BFETCH_MAX_DEPTH="32", BFETCH_BRTC_ENTRIES="4096", BFETCH_MHT_ENTRIES="2048",
                    BFETCH_LOOKAHEAD_WIDTH="4", BFETCH_PER_LOAD_FILTER="1", BFETCH_FILTER_INIT="2",
                    BFETCH_FILTER_THRESHOLD="3")
    same_cycles = same_fetch = 0
    for k, triplet in db.items():
        d = direct.get(k.name, p0[k])
        assert len({r["n"] for r in triplet.values()} | {d["n"]}) == 1
        assert len({r["half_n"] for r in triplet.values()}) == 1
        assert p0[k]["c"] == d["c"] and p0[k]["ipc"] == d["ipc"]
        for tag, r in [("0", p0[k]), ("0", d), ("64", p64[k])]:
            assert all(r["cfg"][key] == value for key,value in expected.items())
            assert r["cfg"]["BFETCH_PROBE_PERIOD"] == tag and r["cfg"]["STRIDE Prefetcher"] == "0"
        for col in ("WINDOW_SIZE","FETCH_WIDTH","FETCH_NUM_BRANCH","FETCH_STOP_AT_INDIRECT",
                    "FETCH_STOP_AT_TAKEN","FETCH_MODEL_ICACHE","PIPELINE_FILL_LATENCY","NUM_LDST_LANES",
                    "NUM_ALU_LANES","PERFECT_BRANCH_PRED","PERFECT_INDIRECT_PRED","WRITE_ALLOCATE"):
            assert len({r["cfg"][col] for r in triplet.values()} | {d["cfg"][col]}) == 1
        assert len({r["cache_shapes"] for r in triplet.values()} | {d["cache_shapes"]}) == 1
        assert "128B block size" in p64[k]["cache_shapes"][-1]
        assert p0[k]["shadow"] and not p64[k]["shadow"]
        assert nopf[k]["pf"] == 0 and nopf[k]["cfg"]["STRIDE Prefetcher"] == "0"
        committed = dict(instructions=d["n"], historical_cohort=int(k in selected),
                         nopf_ipc=nopf[k]["ipc"], p0_ipc=d["ipc"], p64_ipc=p64[k]["ipc"],
                         p0_issued=d["pf"], p64_issued=p64[k]["pf"], p0_cond_misp=d["misp"],
                         v5_cond_misp=p0[k]["misp"])
        assert all(float(table[k][col]) == val for col,val in committed.items())
        if k in selected:
            same_cycles += p0[k]["c"] == d["c"]
            same_fetch += p0[k]["misp"] == d["misp"]
    print("All 105 public reference trace IDs and instruction counts matched. All 105 CSV rows and rank order matched.")
    print(f"16 direct vs v5 controls: equal cycles={same_cycles} equal fetch mispredictions={same_fetch}.")
    headroom = [Path(t).with_suffix(".log") for t in (RESULTS / "round1/candidates_headroom20.txt").read_text().splitlines()]
    domains = sorted({k.parent.name for k in ranked})
    groups = {"selected":selected, "complement":ranked[16:], "all":ranked, "headroom45":headroom,
              **{d:[k for k in ranked if k.parent.name==d] for d in domains}}
    for name, keys in groups.items():
        ratios = [p0[k]["c"]/p64[k]["c"] for k in keys]
        masked = [p64[k]["ipc"]/nopf[k]["ipc"] for k in keys]
        raw_gain = [p64[k]["ipc"]/p0[k]["ipc"] for k in keys]
        print(f"{name:11s} n={len(keys):3} p0/no={pct(p0[k]['ipc']/nopf[k]['ipc'] for k in keys):+8.4f}% "
              f"p64/no={pct(masked):+8.4f}% paired={pct(raw_gain):+8.4f}% "
              f"pairedExact={pct(ratios):+8.4f}% pairedMedian={100*(median(ratios)-1):+8.4f}% "
              f"p64/no<.99={sum(r<.99 for r in masked):2} paired<.99={sum(r<.99 for r in ratios):2} "
              f"paired>.01gain={sum(r>1.01 for r in ratios):2} "
              f"lastHalfPaired={pct(p0[k]['half_c']/p64[k]['half_c'] for k in keys):+8.4f}% "
              f"L1requests={sum(p0[k]['pf'] for k in keys)}->{sum(p64[k]['pf'] for k in keys)}")
    stride = results(RESULTS/"round1/stride")
    assert set(stride) == set(db) and all(stride[k]["n"] == nopf[k]["n"] for k in ranked)
    for group in ("selected", "all"):
        keys = groups[group]
        print(f"{group} p64 vs round1 stride: {pct(p64[k]['ipc']/stride[k]['ipc'] for k in keys):+.4f}%")
        for tag, runs in (("p0",p0), ("p64",p64)):
            demand = sum(runs[k]["l3d"] for k in keys)
            prefetch = sum(runs[k]["l3p"] for k in keys)
            print(f"{group} {tag} modeled LLC demand misses={demand}, prefetch misses={prefetch}, "
                  f"total fills={demand+prefetch} (128 B each)")
    print("Selected category mix:", dict(sorted(Counter(k.parent.name for k in selected).items())))
    print(f"Category-balanced paired geometric (sensitivity): "
          f"{pct(exp(sum(log(p0[k]['c']/p64[k]['c']) for k in groups[d])/len(groups[d])) for d in domains):+.4f}%")
    print(f"All pooled-cycles alternative (executes each once): "
          f"{100*(sum(r['c'] for r in p0.values())/sum(r['c'] for r in p64.values())-1):+.4f}%")
    for idx in (0, 15, 16, 104):
        k=ranked[idx]
        print(f"Rank {idx+1} {k}: p64/no={100*(p64[k]['ipc']/nopf[k]['ipc']-1):+.4f}%")
    for bandwidth in (10, 20):
        paths = sorted((RESULTS/f"sens/W{bandwidth}_oracle").glob("*/*.log"))
        assert {p.relative_to(p.parents[1]) for p in paths} == set(headroom)
        waits = []
        for p in paths:
            text = p.read_text()
            assert "BFETCH_PROBE_PERIOD = 0" in text
            assert f"Main Memory bandwidth: one L3 block every {bandwidth} cycles" in text
            waits.append(float(field(text, r"^Memory requests: \d+, avg bandwidth queueing delay: ([.\d]+) cycles$")))
        print(f"W{bandwidth} historical oracle: {len(paths)} p0, 0 p64, "
              f"reported nonzero mean reservation delay on {sum(w>0 for w in waits)}, "
              f"median per-trace mean={median(waits):.2f}, maximum={max(waits):.2f} cycles.")
    print("Non-oracle historical binary-tag comparisons, 105 matched trace keys each (descriptive):")
    for predictor in ("tourn", "tage", "runlts"):
        off = results(RESULTS / f"main_v5/bf_{predictor}")
        on = results(RESULTS / f"main_v2/bf_{predictor}")
        assert nopf.keys() == off.keys() == on.keys()
        for k in nopf:
            assert off[k]["n"] == on[k]["n"] == nopf[k]["n"]
            assert (off[k]["cfg"]["BFETCH_PROBE_PERIOD"], on[k]["cfg"]["BFETCH_PROBE_PERIOD"]) == ("0","64")
        print(f"{predictor:6s} p0/no={pct(off[k]['ipc']/nopf[k]['ipc'] for k in ranked):+.4f}% "
              f"p64/no={pct(on[k]['ipc']/nopf[k]['ipc'] for k in ranked):+.4f}% "
              f"paired={pct(off[k]['c']/on[k]['c'] for k in ranked):+.4f}%")
    ref_nopf = RESULTS/"main_v1/runlts_nopf"
    for tag in ("v2", "v5"):
        copied = RESULTS/f"main_{tag}/runlts_nopf"
        equal = sum((copied/k).read_bytes() == (ref_nopf/k).read_bytes() for k in ranked)
        print(f"runlts_nopf main_{tag} vs main_v1: {equal}/105 byte-identical per-trace logs.")
    side = {p.name:read_log(p) for p in (RESULTS/'filter/p64').glob('*.log')}
    matches=[k for k in ranked if k.name in side]
    print(f"Side sweep p64 / main_v2 p64, n={len(matches)}: "
          f"cycles match {sum(side[k.name]['c']==p64[k]['c'] for k in matches)}, "
          f"issued match {sum(side[k.name]['pf']==p64[k]['pf'] for k in matches)}.")
    print("Same-instruction-count pairs are not trace identities:",
          sum(n*(n-1)//2 for n in Counter(r['n'] for r in nopf.values()).values()), "pairs in 105.")

if __name__ == "__main__":
    main()
