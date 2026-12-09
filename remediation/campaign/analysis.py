"""Revalidate a frozen campaign and derive paired results in a new directory."""
import argparse
from collections import defaultdict
import csv
import hashlib
import json
import math
from pathlib import Path
import platform
import statistics
import tempfile

from cohort import official_inventory, population_names


HERE = Path(__file__).resolve().parent
TREATMENT_KEYS = ("prefetch", "predictor", "retry_period", "retry_phase")
ROSTERS = {"training105", "selected16", "complement89", "pilot2"}


def canonical(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=True, separators=(",", ":"), allow_nan=False)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def condition(run):
    """Between-trace grouping key. Preserve exact counts separately in each pair."""
    e = dict(run["effective"])
    total = run["trace"]["instructions"]
    warm = e.pop("warmup_instructions")
    if e.pop("measurement_instructions") != total - warm or not 0 <= warm < total:
        raise ValueError("unsupported measurement interval")
    for name in TREATMENT_KEYS:
        del e[name]
    # Preserve the requested *policy* here: a half-window has a different
    # absolute start for each trace. The literal counts are checked within pairs.
    policy = run["requested"].get("warmup", "none")
    return canonical({"build": run["build"], "purpose": run["purpose"],
                      "report_schema": run["report_schema"], "effective": e,
                      "warmup": policy, "argv": run["argv"]})


def build_tables(plan, accepted_rows):
    inventory = official_inventory()
    population = plan["matrix"]["population"]
    names = {r["trace"]["name"] for r in plan["runs"]}
    if population in ROSTERS:
        if names != population_names(population):
            raise ValueError(f"trace roster disagrees with declared {population}")
    elif population not in {"sample-int", "samples"}:
        raise ValueError(f"unsupported population {population}")
    expected_ids = {r["run_id"] for r in plan["runs"]}
    if not names or len(expected_ids) != len(plan["runs"]) or set(accepted_rows) != expected_ids:
        raise ValueError("incomplete or duplicated input rows")

    runs, lookup, groups, settings = [], {}, defaultdict(dict), {}
    for r in sorted(plan["runs"], key=lambda x: x["run_id"]):
        rid = r["run_id"]
        trace, e = r["trace"], r["effective"]
        name = trace["name"]
        if population in ROSTERS and trace["instructions"] != inventory[name]["instructions"]:
            raise ValueError(f"reference count differs: {name}")
        if name in lookup and lookup[name] != trace:
            raise ValueError(f"ambiguous trace identity: {name}")
        lookup[name] = trace
        config = condition(r)
        setting = digest(config.encode())
        settings[setting] = json.loads(config)
        arm = tuple(e[k] for k in TREATMENT_KEYS)
        key = (setting, name)
        if arm in groups[key]:
            raise ValueError(f"duplicate effective arm for {name} in {setting}")
        receipt, metrics = accepted_rows[rid]
        if metrics["instructions"] != e["measurement_instructions"] or metrics["cycles"] <= 0:
            raise ValueError(f"invalid cycle or instruction denominator for {rid}")
        row = {"campaign_id": plan["campaign_id"], "setting": setting,
               "purpose": r["purpose"], "population": population, "trace": name,
               "category": name.split("/")[0], "run_id": rid, "source_revision": r["build"]["source_revision"],
               "binary_sha256": r["build"]["sha256"], "trace_sha256": trace["sha256"],
               **{k: e[k] for k in (*TREATMENT_KEYS, "memory_disambiguation", "core_history_policy",
                                       "bfetch_training_policy")}, "stdout_sha256": receipt["stdout_sha256"],
               "stderr_sha256": receipt["stderr_sha256"],
               "raw_dir": f"runs/{rid}/attempts/{receipt['attempt_id']}", **metrics}
        runs.append(row)
        groups[key][arm] = row

    if len({t["sha256"] for t in lookup.values()}) != len(lookup):
        raise ValueError("multiple names for the same trace content")
    pairs = []
    for setting in sorted(settings):
        template = None
        for name in sorted(names):
            arms = groups.get((setting, name), {})
            if not arms or (template is not None and set(arms) != template):
                raise ValueError(f"missing matched conditions for {name} in {setting}")
            template = set(arms)
            if not any(k[0] == "bfetch" and k[2] > 0 for k in arms):
                raise ValueError("paired analysis needs an enabled retry treatment")
            for (prefetch, pred, period, phase), on in sorted(arms.items()):
                if prefetch != "bfetch":
                    continue
                refs = []
                if period:
                    refs.append(("p0", ("bfetch", pred, 0, 0)))
                for control in ("none", "stride"):
                    key = (control, "none", 0, 0)
                    if key in arms or on["purpose"] in ("architecture", "validation"):
                        refs.append((control, key))
                for label, key in refs:
                    if key not in arms:
                        raise ValueError(f"missing same-condition denominator {key} for {name}")
                    off = arms[key]
                    n = on["instructions"]
                    if n != off["instructions"]:
                        raise ValueError("different measurement windows in pair")
                    pairs.append({"campaign_id": plan["campaign_id"], "purpose": on["purpose"],
                                  "setting": setting, "trace": name, "category": on["category"],
                                  "predictor": pred, "retry_period": period, "retry_phase": phase,
                                  "baseline": label, "treatment_run": on["run_id"],
                                  "baseline_run": off["run_id"], "instructions": n,
                                  "baseline_cycles": off["cycles"], "treatment_cycles": on["cycles"],
                                  "ipc_ratio": off["cycles"] / on["cycles"],
                                  **{f"delta_{m}": on[m] - off[m] for m in
                                     ("memory_read_bytes", "memory_wait_cycles", "ldst_contention",
                                      "prefetch_data_timely", "prefetch_data_late", "retry_data_timely", "retry_data_late",
                                      "retry_issued", "retry_unresolved")},
                                  "regression_gt_1pct": int(100 * off["cycles"] < 99 * on["cycles"])})
    if not pairs:
        raise ValueError("no accepted comparisons")
    return runs, pairs, settings


def summarize(pairs, population, rows_by_id):
    strata = [population] if population != "training105" else ["training105", "selected16", "complement89"]
    key_fields = ("campaign_id", "purpose", "setting", "predictor", "retry_period", "retry_phase", "baseline")
    members = {c: population_names(c) for c in strata if c in ROSTERS}
    groups = defaultdict(list)
    for pair in pairs:
        for stratum in strata:
            if stratum in ROSTERS and stratum != population:
                if pair["trace"] not in members[stratum]:
                    continue
            groups[tuple(pair[k] for k in key_fields) + (stratum,)].append(pair)
    summaries = []
    for key, rows in sorted(groups.items()):
        logs = [math.log(r["ipc_ratio"]) for r in rows]
        category_logs = defaultdict(list)
        for r, value in zip(rows, logs):
            category_logs[r["category"]].append(value)
        totals = {}
        for metric in ("memory_read_bytes", "memory_requests", "memory_wait_cycles", "ldst_contention",
                       "bfetch_issued", "retry_issued", "retry_useful", "retry_unresolved",
                       "prefetch_data_timely", "prefetch_data_late", "retry_data_timely", "retry_data_late"):
            for arm in ("baseline", "treatment"):
                totals[f"{arm}_{metric}"] = sum(rows_by_id[r[f"{arm}_run"]][metric] for r in rows)
        summaries.append(dict(zip((*key_fields, "cohort"), key),
                              n=len(rows), geomean_ratio=math.exp(statistics.fmean(logs)),
                              median_ratio=statistics.median(r["ipc_ratio"] for r in rows),
                              pooled_cycles_ratio=sum(r["baseline_cycles"] for r in rows) /
                                                  sum(r["treatment_cycles"] for r in rows),
                              equal_category_ratio=math.exp(statistics.fmean(
                                  statistics.fmean(x) for x in category_logs.values())),
                              regressions_gt_1pct=sum(r["regression_gt_1pct"] for r in rows), **totals))
    return summaries


def table(path, rows):
    with path.open("x", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def figures(directory, pairs, settings, population):
    import matplotlib as mpl
    from matplotlib import font_manager, ft2font
    from matplotlib.figure import Figure

    panels = defaultdict(list)
    for row in pairs:
        key = (row["setting"], row["predictor"], row["retry_period"], row["retry_phase"], row["baseline"])
        panels[key].append(row)
    directory.mkdir()
    rc = {**mpl.rcParamsDefault, "svg.hashsalt": "bfetch-analysis-v2",
          "font.family": "DejaVu Sans", "svg.fonttype": "path"}
    selected = population_names("selected16") if population == "training105" else set()
    with mpl.rc_context(rc):
        font = Path(font_manager.findfont("DejaVu Sans", fallback_to_default=False))
        for (setting, pred, period, phase, baseline), rows in sorted(panels.items()):
            series = [(population, rows)]
            if population == "training105":
                series.extend([("selected16", [r for r in rows if r["trace"] in selected]),
                               ("complement89", [r for r in rows if r["trace"] not in selected])])
            fig = Figure(figsize=(7.2, 4.2), layout="constrained")
            ax = fig.subplots()
            ax.axvline(0, color="0.5", ls="--", lw=1)
            for (name, group), color in zip(series, ("#285575", "#ac4d21", "#488134")):
                gains = sorted((r["ipc_ratio"] - 1) * 100 for r in group)
                cdf = [0, *(100 * (i + 1) / len(group) for i in range(len(group)))]
                ax.step([gains[0], *gains], cdf, where="post", color=color, lw=1.6,
                        label=f"{name} (n={len(group)})")
            ax.legend(fontsize=8)
            info = settings[setting]
            e = info["effective"]
            window = info["warmup"]
            fig.suptitle(f"{pred}, period {period}, phase {phase} vs {baseline}")
            ax.set(xlabel="Paired IPC change (%)", ylabel="Cumulative traces (%)", ylim=(0, 105))
            ax.set_title(f"{info['purpose']} · executable {info['build']['sha256'][:12]} · setting {setting[:12]}\n"
                         f"{e['core_branch_predictor']} core · W={e['memory_cycles_per_block']} · "
                         f"warmup={window} · memory={e['memory_disambiguation']}\n"
                         f"core history={e['core_history_policy']} · B-Fetch training={e['bfetch_training_policy']}",
                         fontsize=9)
            path = directory / f"{setting}-{pred}-p{period}-phase{phase}-vs-{baseline}.svg"
            fig.savefig(path, format="svg", metadata={"Date": None, "Description":
                        f"Campaign {rows[0]['campaign_id']}, machine setting {setting}."})
    return {"matplotlib": mpl.__version__, "freetype": ft2font.__freetype_version__,
            "base_font_sha256": digest(font.read_bytes())}


def derive(plan_path, results, assets, destination, expect_id=None):
    from manifest import load_plan
    from runner import coverage

    for raw_root in (results, assets):
        if destination.resolve().is_relative_to(Path(raw_root).resolve()):
            raise ValueError("derived output must be outside the raw and asset stores")
    if destination.exists():
        raise ValueError(f"derived destination already exists: {destination}")
    plan = load_plan(plan_path)
    if expect_id is None and plan["matrix"]["purpose"] == "architecture":
        raise ValueError("architectural analysis requires the independently registered --expect-id")
    if expect_id is not None and plan["campaign_id"] != expect_id:
        raise ValueError("plan differs from the registered campaign ID")
    validated = {}
    state = coverage(plan, results, assets, evidence=validated)
    if not state["complete"]:
        raise ValueError(f"incomplete campaign: {canonical(state)}")
    runs, pairs, settings = build_tables(plan, validated)
    summaries = summarize(pairs, plan["matrix"]["population"], {r["run_id"]: r for r in runs})
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as tmp:
        out = Path(tmp) / "derived"
        out.mkdir()
        table(out / "runs.csv", runs)
        table(out / "pairs.csv", pairs)
        table(out / "summary.csv", summaries)
        (out / "settings.json").write_text(canonical(settings) + "\n")
        (out / "plan.json").write_text(canonical(plan) + "\n")
        renderer = figures(out / "figures", pairs, settings, plan["matrix"]["population"])
        files = {str(p.relative_to(out)): digest(p.read_bytes()) for p in sorted(out.rglob("*")) if p.is_file()}
        sources = {name: digest((HERE / name).read_bytes()) for name in
                   ("analysis.py", "cohort.py", "manifest.py", "report.py", "runner.py", "protocol.py")}
        metadata = {"schema": "bfetch-analysis-v2", "campaign_id": plan["campaign_id"], "files": files,
                    "sources": sources, "python": platform.python_version(), "renderer": renderer,
                    "validated_runs": len(runs), "paired_rows": len(pairs)}
        (out / "provenance.json").write_text(canonical(metadata) + "\n")
        out.rename(destination)
    return metadata


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("plan", "assets", "results", "out"):
        parser.add_argument(f"--{name}", required=True, type=Path)
    parser.add_argument("--expect-id", help="preregistered campaign SHA-256 (required for architecture)")
    args = parser.parse_args()
    print(canonical(derive(args.plan, args.results, args.assets, args.out, args.expect_id)))
