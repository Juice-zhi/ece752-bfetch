"""Reconstruct treatment selection, matched windows, shadow coverage and W sensitivity.

Invoke from the root of the forensic branch. No project or audit parser is imported.
Pass a new output directory for the CSVs. Every CSV uses paths relative to results/.
"""
import csv
import hashlib
import re
import statistics
import sys
from pathlib import Path

root = Path("results")
out = Path(sys.argv[1])
out.mkdir(exist_ok=True, parents=True)
manifest = {}


def write_csv(name, rows):
    with (out / name).open("w", newline="") as stream:
        writer = csv.DictWriter(stream, rows[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def read(path):
    data = (root / path).read_bytes()
    manifest[path] = hashlib.sha256(data).hexdigest()
    return data.decode()


def one(pattern, data):
    found = re.findall(pattern, data, re.MULTILINE)
    if len(found) != 1:
        raise ValueError(f"Expected one {pattern!r}, found {len(found)}")
    return found[0]


def scalar(label, data):
    return int(one(rf"^{label}\s*= (\d+)$", data))


def perf(path):
    data = read(path)
    instr = scalar("instructions", data)
    cycles = scalar("cycles", data)
    assert instr == int(one(r"^ Read (\d+) instrs\s*$", data))
    assert one(r"^(EOF)$", data)
    assert f"{instr / cycles:.4f}" == one(r"^IPC\s*= ([\d.]+)$", data)
    half_instr, half_cycles = map(int, one(
        r"MEASUREMENTS \(50 Perc instructions\)[^\n]*\n[^\n]*\n\s*(\d+)\s+(\d+)", data
    ))
    return instr, cycles, half_instr, half_cycles


def gm(ratios):
    return 100 * (statistics.geometric_mean(ratios) - 1)


def main():
    with open("cbp2025/reference_results_training_set.csv") as stream:
        expected = {str(Path(row["Workload"]) / Path(row["Run"]).with_suffix(".log")):
                    int(row["Instr"]) for row in csv.DictReader(stream)}
    assert len(expected) == 105
    rows = []
    for key, ref_n in sorted(expected.items()):
        row = {"key": key, "category": key.split("/")[0]}
        for arm, folder in (("base", "round1/nopf"), ("off", "main_v5/bf_oracle"),
                            ("on", "main_v2/bf_oracle"), ("stride", "round1/stride")):
            n, c, hn, hc = perf(f"{folder}/{key}")
            assert n == ref_n
            row[arm] = c
            assert hn == row.get("window_instr", hn)
            row["window_instr"] = hn
            row[arm + "_window"] = hc
        row["instr"] = ref_n
        row["selected"] = int((root / "noprobe_test" / Path(key).name).exists())
        row["paired_pct"] = 100 * (row["off"] / row["on"] - 1)
        row["window_paired_pct"] = 100 * (row["off_window"] / row["on_window"] - 1)
        rows.append(row)
    rows.sort(key=lambda r: r["base"] / r["on"], reverse=True)
    assert [r["selected"] for r in rows] == [1] * 16 + [0] * 89
    write_csv("oracle-windows.csv", rows)
    for label, subset in (("top16", rows[:16]), ("rest89", rows[16:]), ("all", rows)):
        print(label, *(f"{gm(r[a]/r[b] for r in subset):+.5f}%" for a,b in (
            ("base", "off"), ("base", "on"), ("off","on"), ("off_window", "on_window"), ("stride","on"))))
    half_fraction = [r["window_instr"]/r["instr"] for r in rows]
    print(f"suffix instruction fraction min={min(half_fraction):.6f} max={max(half_fraction):.6f}")
    sign = sum((r["paired_pct"] > 0) != (r["window_paired_pct"] > 0)
               for r in rows if r["paired_pct"] and r["window_paired_pct"])
    print("pairs with opposite nonzero signs under the two windows:", sign)

    sensitivity = []
    for name, unbounded in (("nopf","round1/nopf"), ("stride","round1/stride"),
                            ("oracle","main_v5/bf_oracle"), ("tage","main_v5/bf_tage"),
                            ("tourn","main_v5/bf_tourn"), ("runlts","main_v5/bf_runlts")):
        for w in (10,20):
            arm = f"sens/W{w}_{name}"
            keys = [str(p.relative_to(root / arm)) for p in sorted((root / arm).glob("*/*.log"))]
            assert len(keys) == 45
            pairs = []
            for key in keys:
                n, cb, _, _ = perf(f"{unbounded}/{key}")
                wn, cw, _, _ = perf(f"{arm}/{key}")
                assert n == wn == expected[key]
                data = read(f"{arm}/{key}")
                assert f"Main Memory bandwidth: one L3 block every {w} cycles" in data
                assert re.search(r"^L3\$:[^\n]*128B block size", data, re.M)
                if name not in {"nopf", "stride"}:
                    assert scalar("BFETCH_PROBE_PERIOD", data) == 0
                wait = float(one(r"^Memory requests: \d+, avg bandwidth queueing delay: ([\d.]+) cycles$", data))
                pairs.append((cb / cw, wait))
                sensitivity.append(dict(arm=name, width=w, key=key, unrestricted_cycles=cb,
                                        restricted_cycles=cw, mean_bandwidth_delay=wait))
            ratio = gm(r for r,_ in pairs)
            worst = 100 * (min(r for r,_ in pairs)-1)
            print(f"W{w} {name}: unrestricted-to-W IPC change={ratio:+.4f}%, worst={worst:+.3f}%,"
                  f" wait>0 on {sum(d>0 for _,d in pairs)}/45")
    write_csv("bandwidth.csv", sensitivity)

    # Publication check on the v5 shadow claim using matched TAGE and true-value RUNLTS.
    # Equal bin counts are necessary but cannot establish identical branch identity sequences.
    shadow = []
    arch = root / "shadow_v5/runlts_fresh"
    for log in sorted(arch.glob("*/*.log")):
        key = str(log.relative_to(arch))
        def bins(path):
            data = read(path)
            return {bucket: (int(n), int(n) - int(ok)) for bucket,n,ok in re.findall(
                r"^Shadow core predictor at depth (\d+-\d+) : (\d+) checked, (\d+) correct$",
                data, re.M)}
        tage, fresh = bins("main_v5/bf_oracle/" + key), bins("shadow_v5/runlts_fresh/" + key)
        assert set(tage) == set(fresh) and len(tage) == 8
        for depth, (n, miss) in tage.items():
            shadow.append(dict(key=key, depth=depth, tage_n=n, runlts_fresh_n=fresh[depth][0],
                               tage_miss=miss, runlts_fresh_miss=fresh[depth][1]))
    write_csv("shadow-coverage.csv", shadow)
    print(f"v5 start-value RUNLTS tracked in designated directory: {len(list((root/'shadow_v5/runlts').glob('*/*.log')))}")
    mismatches = [r for r in shadow if r["tage_n"] != r["runlts_fresh_n"]]
    print(f"true-values versus TAGE unequal denominators: {len(mismatches)} / {len(shadow)} cells")
    for depth in ("0-0", "16-31"):
        group = [r for r in shadow if r["depth"] == depth]
        print(f"{depth} N={len(group)} misses {sum(r['tage_miss'] for r in group)} TAGE vs"
              f" {sum(r['runlts_fresh_miss'] for r in group)} RUNLTS fresh")
    write_csv("inputs.csv", [dict(path=k, sha256=v) for k,v in sorted(manifest.items())])


if __name__ == "__main__":
    main()
