"""Reconstruct the status-report oracle comparison from the original raw logs."""
import argparse
import csv
import re
from pathlib import Path
from statistics import geometric_mean, mean

from parse_logs import parse


ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
ORACLE_CONFIG = {
    "BFETCH": "1", "BFETCH_LOOKAHEAD_PREDICTOR": "oracle",
    "BFETCH_CONF_THRESHOLD": "0.75", "BFETCH_MAX_DEPTH": "32",
    "BFETCH_BRTC_ENTRIES": "4096", "BFETCH_MHT_ENTRIES": "2048",
    "BFETCH_LOOKAHEAD_WIDTH": "4", "BFETCH_PER_LOAD_FILTER": "1",
    "BFETCH_FILTER_INIT": "2", "BFETCH_FILTER_THRESHOLD": "3",
}


def read_run(path, period=None):
    text = path.read_text()
    expected = {"PERFECT_BRANCH_PRED": "1", "STRIDE Prefetcher": "0"}
    if period is not None:
        expected.update(ORACLE_CONFIG, BFETCH_PROBE_PERIOD=str(period))
        if "Main Memory bandwidth: unlimited" not in text:
            raise ValueError(f"Missing unlimited bandwidth at {path}")
    lines = set(text.splitlines())
    for key, value in expected.items():
        if f"{key} = {value}" not in lines:
            raise ValueError(f"Expected {key} = {value} at {path}")
    metrics = parse(text)
    if period:
        eligible = int(re.search(r"^Candidates let through as filter probes :(\d+)$",
                                 text, re.M)[1])
        blocked = eligible + int(metrics["bf_filtered"])
        if eligible != blocked // period:
            raise ValueError(f"Blocked-candidate interval mismatch at {path}")
    if period is None and int(metrics["l1_pf_acc"]) != 0:
        raise ValueError(f"Expected zero L1 prefetches at {path}")
    for field in ("instructions", "cycles", "ipc"):
        if float(metrics[field]) <= 0:
            raise ValueError(f"Invalid {field} at {path}")
    return metrics


def inputs(directory):
    return {path.relative_to(directory) for path in directory.glob("*/*.log")}


def collect():
    base = RESULTS / "round1/nopf"
    p64 = RESULTS / "main_v2/bf_oracle"
    p0 = RESULTS / "main_v5/bf_oracle"
    cohort = RESULTS / "noprobe_test"
    paths = inputs(base)
    if len(paths) != 105 or paths != inputs(p64) or paths != inputs(p0):
        raise ValueError("Expected identical 105 trace IDs in the three complete runs")
    rows = []
    for path in sorted(paths):
        nopf = read_run(base / path)
        enabled = read_run(p64 / path, 64)
        disabled = read_run(p0 / path, 0)
        selected = (cohort / path.name).exists()
        direct = read_run(cohort / path.name, 0) if selected else disabled
        if {run["instructions"] for run in (enabled, disabled, direct)} != {nopf["instructions"]}:
            raise ValueError(f"Instruction count mismatch for {path}")
        if selected and direct["cycles"] != disabled["cycles"]:
            raise ValueError(f"noprobe_test and main_v5 disagree on cycles for {path}")
        rows.append({
            "trace": path.with_suffix(".gz").as_posix(), "historical_cohort": int(selected),
            "instructions": int(nopf["instructions"]), "nopf_ipc": float(nopf["ipc"]),
            "p0_ipc": float(direct["ipc"]), "p64_ipc": float(enabled["ipc"]),
            "p0_issued": int(direct["bf_issued"]), "p64_issued": int(enabled["bf_issued"]),
            "p0_cond_misp": int(direct["cond_misp"]), "v5_cond_misp": int(disabled["cond_misp"]),
        })
    rows.sort(key=lambda r: -r["p64_ipc"] / r["nopf_ipc"])
    selected_paths = {Path(r["trace"]).with_suffix(".log").name for r in rows[:16]}
    if selected_paths != {p.name for p in cohort.glob("*.log")}:
        raise ValueError("Archived disabled subset differs from the top 16 v2 gains")
    return rows


def report(rows):
    changed = sum(r["p0_cond_misp"] != r["v5_cond_misp"] for r in rows[:16])
    print(f"Selected disabled vs v5: 16 equal cycle counts, {changed} distinct fetch-misprediction counts")
    for group, cohort in (("selected", rows[:16]), ("all", rows)):
        print(f"{group} ({len(cohort)} traces)")
        for config in ("p0", "p64"):
            ratios = [r[f"{config}_ipc"] / r["nopf_ipc"] for r in cohort]
            traffic = sum(r[f"{config}_issued"] for r in cohort)
            print(f"  {config}: geometric {geometric_mean(ratios)-1:+.4%}, "
                  f"arithmetic {mean(ratios)-1:+.4%}, "
                  f"{sum(x < .99 for x in ratios)} slower by >1%, {traffic} issued")
        paired = geometric_mean(r["p64_ipc"] / r["p0_ipc"] for r in cohort)
        print(f"  paired p64/p0: {paired-1:+.4%}")
    for r in (rows[15], rows[16], rows[-1]):
        print(f"  {r['trace']}: p64 over nopf {r['p64_ipc']/r['nopf_ipc']-1:+.4%}")


def compare_rerun(rows, directory):
    """Unversioned text cannot authenticate the trace or executable of a new run."""
    raise ValueError("Fresh comparisons require a campaign plan and validated receipts. "
                     "See remediation/campaign/README.md. Archived reconstruction uses --csv.")


def draw(rows, path):
    import matplotlib.pyplot as plt

    fig, (summary, distribution) = plt.subplots(1, 2, figsize=(10, 4),
                                                 gridspec_kw={"width_ratios": [1, 1.4]})
    for config, label, offset, color in (("p0", "Disabled", -0.18, "#435a68"),
                                          ("p64", "Retry every 64", 0.18, "#a94a22")):
        values = [100 * (r[f"{config}_ipc"] / r["nopf_ipc"] - 1) for r in rows]
        values_by_group = [100 * (geometric_mean(r[f"{config}_ipc"] / r["nopf_ipc"]
                                                  for r in group) - 1)
                           for group in (rows[:16], rows)]
        bars = summary.bar([offset, 1 + offset], values_by_group, .32, color=color)
        summary.bar_label(bars, fmt="%.2f", padding=3)
        distribution.scatter(range(1, len(rows) + 1), values, s=12, color=color,
                             alpha=.82, label=label)
    summary.set(xticks=[0, 1], xticklabels=["Selected 16", "All 105"],
                ylabel="Geometric mean IPC gain (%)", ylim=(0, 27))
    distribution.axhline(0, color=".55", linewidth=.7)
    distribution.axvline(16.5, color=".65", linestyle=":", linewidth=1)
    distribution.set(xlabel="Trace rank by retry-enabled gain", ylabel="Per-trace IPC gain (%)")
    distribution.legend(frameon=False)
    fig.suptitle("Archived oracle B-Fetch gains over no prefetching")
    fig.tight_layout()
    fig.savefig(path, dpi=170)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, help="write the per-trace evidence table")
    parser.add_argument("--figure", type=Path, help="write the presentation figure (matplotlib)")
    parser.add_argument("--compare-rerun", type=Path,
                        help="compare 16 same-build runs in DIRECTORY/{nopf,p0,p64}/category/")
    args = parser.parse_args()
    if args.compare_rerun:
        parser.error("Loose rerun logs lack run identity. Use remediation/campaign/analysis.py "
                     "with the pinned plan, assets and receipts.")
    rows = collect()
    report(rows)
    if args.csv:
        with args.csv.open("w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    if args.figure:
        draw(rows, args.figure)


if __name__ == "__main__":
    main()
