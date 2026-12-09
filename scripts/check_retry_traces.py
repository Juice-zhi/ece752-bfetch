"""Collect small trace experiments and compare complete simulator reports."""
import argparse
import csv
from concurrent.futures import ThreadPoolExecutor
import difflib
import gzip
import hashlib
import json
from pathlib import Path
import platform
import subprocess
import sys

from parse_logs import parse

ROOT = Path(__file__).resolve().parents[1]
COUNTS = {"fp": 997741, "int": 997301}
KNOBS = "brtc=4096,mht=2048,width=4"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def cases(family):
    modes = ("oracle", "tournament", "core") if family == "tage" else ("core",)
    for trace in COUNTS:
        for mode in modes:
            for period in (0, 64):
                yield trace, mode, period, 0
    if family == "tage":
        yield "int", "oracle", None, 0
        yield "fp", "tournament", 7, 0
        for period in (0, 64):
            yield "int", "oracle", period, 20


def sample_path(trace):
    return f"cbp2025/sample_traces/{trace}/sample_{trace}_trace.gz"


def invocation(binary, case):
    trace, mode, period, bandwidth = case
    knobs = KNOBS if period is None else f"{KNOBS},probe={period}"
    command = [str(binary), "-b", "-N", "-B", mode, "-K", knobs]
    if bandwidth:
        command.extend(["-W", str(bandwidth)])
    return [*command, sample_path(trace)]


def collect(args):
    binary = args.binary.resolve()
    def capture(*cmd):
        return subprocess.check_output(cmd, cwd=ROOT, text=True).strip()

    traces = {t: Path(sample_path(t)) for t in COUNTS}
    meta = {
        "family": args.family, "binary": str(binary), "binary_sha256": sha(binary),
        "checkout_head": capture("git", "rev-parse", "HEAD"),
        "checkout_status": capture("git", "status", "--porcelain=v1"),
        "cwd": str(ROOT), "command": sys.argv,
        "source_build": args.build,
        "compiler": capture("g++", "-dumpfullversion"), "platform": platform.platform(),
        "python": platform.python_version(), "seed": "no seed option",
        "trace_sha256": {str(p): sha(ROOT / p) for p in traces.values()},
    }

    def simulate(task):
        (trace, mode, period, bandwidth), repeat = task
        command = invocation(binary, task[0])
        run = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
        if run.returncode or f"instructions = {COUNTS[trace]}\n" not in run.stdout:
            raise RuntimeError(f"{command}: failed or incomplete\n{run.stderr}\n{run.stdout[-800:]}")
        configured = f"BFETCH_PROBE_PERIOD = {period or 0}\n"
        if configured not in run.stdout:
            raise ValueError(f"Missing expected period in {command}")
        return {"case": [trace, mode, period, bandwidth], "repeat": repeat,
                "argv": command, "exit_code": run.returncode,
                "stdout": run.stdout, "stderr": run.stderr}

    tasks = [(case, i) for case in cases(args.family) for i in range(1, args.repeats + 1)]
    with ThreadPoolExecutor(args.jobs) as pool:
        rows = list(pool.map(simulate, tasks))
    content = "\n".join(map(json.dumps, [meta, *rows])) + "\n"
    # Exclusive creation keeps an old manifest from silently becoming a new experiment.
    with args.output.open("xb") as stream:
        stream.write(gzip.compress(content.encode(), mtime=0))
    print(f"{len(rows)} completed simulations written to {args.output}")


def read_rows(path):
    with gzip.open(path, "rt") as f:
        meta = json.loads(next(f))
        rows = [json.loads(line) for line in f]
    expected_hashes = {sample_path(trace): sha(ROOT / sample_path(trace)) for trace in COUNTS}
    if meta["family"] not in {"tage", "runlts"} or meta["trace_sha256"] != expected_hashes:
        raise ValueError("Legacy sample family or input hashes do not match")
    valid_cases = set(cases(meta["family"]))
    seen = set()
    for r in rows:
        case = tuple(r["case"])
        key = case, r["repeat"]
        if (case not in valid_cases or key in seen or type(r["repeat"]) is not int
                or r["repeat"] not in (1, 2)):
            raise ValueError(f"Unexpected or duplicate legacy sample {key}")
        if type(r["exit_code"]) is not int or r["exit_code"] != 0:
            raise ValueError(f"Failed legacy process {key}")
        if r["argv"] != invocation(meta["binary"], case) or r["stderr"]:
            raise ValueError(f"Unexpected legacy command or diagnostics {key}")
        t, mode, period, bandwidth = case
        raw = r["stdout"]
        parsed = parse(raw)
        required = [f"BFETCH_PROBE_PERIOD = {period or 0}", f"BFETCH_LOOKAHEAD_PREDICTOR = {mode}",
                    "PERFECT_BRANCH_PRED = 1", "PERFECT_CACHE = 0", "STRIDE Prefetcher = 0",
                    f"Main Memory bandwidth: one L3 block every {bandwidth} cycles" if bandwidth
                    else "Main Memory bandwidth: unlimited"]
        if (parsed["instructions"] != str(COUNTS[t]) or
                any(raw.splitlines().count(line) != 1 for line in required)):
            raise ValueError(f"Legacy report configuration or instruction count differs {key}")
        seen.add(key)
    if not rows or not all((case, 1) in seen for case in valid_cases):
        raise ValueError("Incomplete legacy reference coverage")
    return meta, rows


def check_counters(row):
    fields = parse(row["stdout"])
    n = {k[6:]: int(v) for k, v in fields.items() if k.startswith("retry_")}
    period = row["case"][2] or 0
    checks = {
        "disabled": bool(period) or all(v == 0 for k, v in n.items() if k != "blocked_candidates"),
        "unlimited bandwidth wait": bool(row["case"][3]) or n["memory_wait_cycles"] == 0,
        "blocked": n["blocked_candidates"] == int(fields["bf_filtered"]) + n["eligible"],
        "opportunities": n["opportunities"] == (n["blocked_candidates"] if period else 0),
        "interval": n["eligible"] == (n["opportunities"] // period if period else 0),
        "admission": n["eligible"] == sum(n[k] for k in
                         ("recent_duplicates", "queue_duplicates", "queue_full", "queued")),
        "queue outcomes": n["issued"] + n["expired"] <= n["queued"],
        "fill outcomes": n["l1_redundant"] + n["useful"] + n["unused_evictions"] <= n["issued"],
        "positive feedback": n["blocked_to_allowed"] <= n["score_increases"] <= n["useful"],
        "negative feedback": n["allowed_to_blocked"] <= n["score_decreases"] <= n["unused_evictions"],
        "recovery": n["recovered_pcs_later_allowed"] <= n["recovered_pcs"] <= n["blocked_to_allowed"],
        "memory traffic": n["memory_requests"] <= n["issued"] - n["l1_redundant"],
    }
    for label, ok in checks.items():
        if not ok:
            raise SystemExit(f"{row['case']}: {label} conservation failure")


def summarize(args):
    meta, rows = read_rows(args.data)
    writer = None
    for row in rows:
        trace, mode, period, bandwidth = row["case"]
        d = parse(row["stdout"])
        record = dict(trace=trace, family=meta["family"], mode=mode, period=period,
                      bandwidth=bandwidth, repeat=row["repeat"])
        fields = ["instructions", "cycles", "ipc", "bf_candidates", "bf_filtered", "bf_issued",
                  "cond_misp", "l1_pf_miss", "l2_pf_miss", "l3_pf_miss"]
        fields.extend(k for k in d if k.startswith("retry_"))
        record.update((k, d[k]) for k in fields)
        if writer is None:
            writer = csv.DictWriter(sys.stdout, fieldnames=record, lineterminator="\n")
            writer.writeheader()
        writer.writerow(record)


def compare(args):
    ref_meta, ref_rows = read_rows(args.reference)
    meta, rows = read_rows(args.revised)
    if meta["trace_sha256"] != ref_meta["trace_sha256"] or meta["family"] != ref_meta["family"]:
        raise SystemExit("Trace or predictor mismatch")
    first = {tuple(r["case"]): r for r in ref_rows if r["repeat"] == 1}
    observed = {}
    if set(first) != set(cases(meta["family"])):
        raise SystemExit("Incomplete reference matrix")
    for r in ref_rows:
        original = first[tuple(r["case"])]
        if r["stdout"] != original["stdout"] or r["stderr"] != original["stderr"]:
            raise SystemExit(f"Unstable reference repeat: {r['case']}")
    for r in rows:
        check_counters(r)
        key = tuple(r["case"])
        ref = first[key]
        # Preserve every historical line: configuration, architectural counters,
        # derived metrics, repeated tables, whitespace, stderr and EOF status.
        legacy = "".join(s for s in r["stdout"].splitlines(True) if not s.startswith("Retry "))
        if legacy != ref["stdout"] or ref["stderr"] != r["stderr"]:
            detail = difflib.unified_diff(ref["stdout"].splitlines(), legacy.splitlines(), n=1)
            raise SystemExit(f"Baseline mismatch {key}, repeat {r['repeat']}\n" + "\n".join(detail))
        if key in observed and observed[key] != (r["stdout"], r["stderr"]):
            raise SystemExit(f"Repeated simulation differs: {key}")
        observed[key] = r["stdout"], r["stderr"]
    expected = {(case, i) for case in first for i in (1, 2)}
    if len(rows) != len(expected) or {(tuple(r["case"]), r["repeat"]) for r in rows} != expected:
        raise SystemExit("Expected two complete revised runs per configuration")
    default = ("int", "oracle", None, 0)
    if default in observed and observed[default] != observed[("int", "oracle", 0, 0)]:
        raise SystemExit("Omitted and explicit zero probe configuration differ")
    print(f"PASS {len(rows)} revised runs, {len(first)} full-report baseline comparisons and repeat pairs")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    run = sub.add_parser("collect")
    run.add_argument("family", choices=["tage", "runlts"])
    run.add_argument("binary", type=Path)
    run.add_argument("output", type=Path)
    run.add_argument("--repeats", type=int, choices=(1, 2), default=1)
    run.add_argument("--jobs", type=int, default=1)
    run.add_argument("--build", required=True, help="source identity and build command or frozen artifact identity")
    check = sub.add_parser("compare")
    check.add_argument("reference", type=Path)
    check.add_argument("revised", type=Path)
    summary = sub.add_parser("summarize")
    summary.add_argument("data", type=Path)
    args = parser.parse_args()
    if args.action == "collect":
        collect(args)
    elif args.action == "compare":
        compare(args)
    else:
        summarize(args)


if __name__ == "__main__":
    main()
