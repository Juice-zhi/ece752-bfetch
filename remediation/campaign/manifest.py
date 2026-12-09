#!/usr/bin/env python3
"""Generate, seal and independently expand B-Fetch v2 experiment matrices."""
import argparse
import copy
import hashlib
import itertools
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
ARGV = ["./simulator", "--campaign-input", "run.json", "trace.gz"]
REPORT = "bfetch-report-v2"
PLAN = "bfetch-plan-v2"
SAMPLES = {
    "int/sample_int_trace.gz": (997301, 1398973, "b0f1389085ff737b813b58e03950e45060df29e58cf1433b07f9556800edd810"),
    "fp/sample_fp_trace.gz": (997741, 1235871, "2bb41fdbd05e67c4f2cc40edfab9a963d2d1c101b4492e7771bb5cc085d2ce2c"),
}

# Reviewed, integrated builds only. Add the digest of the entire build attestation
# here after the simulator, report and predictor contracts have passed review.
# The attestation binds the exact binary and review artifacts to the source tree.
# Key = digest of reviewed build (including gate evidence). Each set contains
# reviewed architecture run IDs, which bind trace, exact window and effective
# configuration. Registration happens in the supervisor AFTER sealing the plan.
APPROVED_BUILDS = {}
PREDICTORS = {"oracle", "tournament", "tage-sc-l", "runlts"}
MAX_U64 = 2**64 - 1


def canonical(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True, allow_nan=False,
                      separators=(",", ":")).encode("ascii")


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def sha256_file(path):
    with open(path, "rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest() if hasattr(hashlib, "file_digest") else _stream_hash(source)


def _stream_hash(source):
    hasher = hashlib.sha256()
    for chunk in iter(lambda: source.read(1024 * 1024), b""):
        hasher.update(chunk)
    return hasher.hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def keys(obj, names, label):
    require(type(obj) is dict and set(obj) == set(names), f"unexpected or missing {label} fields")


def uint(value, label, low=0, high=MAX_U64):
    require(type(value) is int and low <= value <= high, f"invalid {label}")
    return value


def hexdigest(value, n, label):
    require(type(value) is str and re.fullmatch(f"[0-9a-f]{{{n}}}", value), f"invalid {label}")


def read_json(path):
    def unique(pairs):
        result = {}
        for name, value in pairs:
            require(name not in result, f"duplicate JSON key {name}")
            result[name] = value
        return result

    def no_float(value):
        raise ValueError(f"noninteger JSON number {value}")

    return json.loads(Path(path).read_bytes().decode("utf-8"), object_pairs_hook=unique,
                      parse_float=no_float, parse_constant=no_float)


def publish_json(path, obj):
    """Never overwrite an existing declaration, including when two planners race."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        tmp = Path(stream.name)
        try:
            stream.write(canonical(obj) + b"\n")
            stream.flush()
            os.fsync(stream.fileno())
            os.link(tmp, path)
        finally:
            tmp.unlink()


def stage(path, assets):
    """Copy once per input, verify the actual bytes, publish by digest."""
    assets = Path(assets)
    assets.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=assets, delete=False) as stream:
        tmp = Path(stream.name)
        try:
            with Path(path).open("rb") as src:
                shutil.copyfileobj(src, stream)
            stream.flush()
            os.fsync(stream.fileno())
            sha = sha256_file(tmp)
            size = tmp.stat().st_size
            require(size > 0, f"empty asset {path}")
            dest = assets / sha
            tmp.chmod(0o444)
            try:
                os.link(tmp, dest)
            except FileExistsError:
                require(dest.is_file() and not dest.is_symlink() and sha256_file(dest) == sha,
                        f"corrupt existing asset {dest}")
            return sha, size
        finally:
            tmp.unlink()


def inventory(population):
    if population in ("sample-int", "samples"):
        return {n: v[0] for n, v in SAMPLES.items() if population == "samples" or n.startswith("int/")}
    from cohort import official_inventory, population_names
    names = population_names(population)
    return {n: row["instructions"] for n, row in official_inventory().items() if n in names}


def validate_trace(trace):
    keys(trace, ["name", "bytes", "instructions", "sha256"], "trace")
    require(type(trace["name"]) is str and
            re.fullmatch(r"[a-zA-Z0-9_-]+/[a-zA-Z0-9_-]+\.gz", trace["name"]), "invalid trace name")
    hexdigest(trace["sha256"], 64, "trace SHA-256")
    uint(trace["bytes"], "trace byte length", 1)
    uint(trace["instructions"], "trace instruction count", 1)
    if trace["name"] in SAMPLES:
        require((trace["instructions"], trace["bytes"], trace["sha256"]) == SAMPLES[trace["name"]],
                "sample trace differs from repository reference")


def validate_build(build, purpose, executable):
    keys(build, ["source_revision", "source_tree", "clean", "sha256", "bytes", "recipe", "toolchain",
                 "dependencies", "target", "linkage", "capabilities", "core_family", "gate_evidence"], "build")
    hexdigest(build["source_revision"], 40, "Git revision")
    hexdigest(build["source_tree"], 40, "Git tree")
    hexdigest(build["sha256"], 64, "executable digest")
    uint(build["bytes"], "executable byte length", 1)
    require(type(build["clean"]) is bool, "clean must be Boolean")
    require(type(build["recipe"]) is list and build["recipe"] and all(
        type(arg) is str and arg for arg in build["recipe"]), "invalid build recipe")
    for k in ("target", "linkage"):
        require(type(build[k]) is str and build[k], f"empty build {k}")
    for k in ("toolchain", "dependencies"):
        require(type(build[k]) is dict and build[k] and all(
            type(v) is str and v for v in build[k].values()), f"invalid build {k}")
    capabilities = build["capabilities"]
    require(type(capabilities) is list and all(type(x) is str for x in capabilities)
            and capabilities == sorted(set(capabilities)) and set(capabilities) <= PREDICTORS
            and capabilities, "invalid predictor capabilities")
    require(type(build["gate_evidence"]) is dict, "invalid gate evidence")
    for value in build["gate_evidence"].values():
        hexdigest(value, 64, "review artifact digest")
    require(purpose in ("transport", "validation", "architecture"), "invalid purpose")
    if purpose == "transport":
        require(build["core_family"] == "transport-fixture", "transport requires the controlled-worker family")
    if purpose in ("architecture", "validation"):
        family = build["core_family"]
        require(family in ("tage-sc-l", "runlts"), "unrecognized compiled core family")
        require(set(capabilities) <= {family, "tournament", "oracle"}, "inconsistent linked predictor capabilities")
        require(build["clean"] and build["linkage"] == "static-elf", "architecture requires clean static build")
        if purpose == "validation":
            require(family == "tage-sc-l", "no validated RUNLTS adapter for local runs")
        if executable and purpose == "architecture":
            required_gates = {"simulator", "report", "core:" + family, *build["capabilities"]}
            require(required_gates <= build["gate_evidence"].keys(), "missing source/build/predictor gate evidence")
            require(digest(build) in APPROVED_BUILDS, "architectural execution blocked: unreviewed build")
        if executable:
            require(build["target"] == "linux-x86_64", "requires static Linux x86-64 target")


# Supported settings are intentionally narrower than the legacy atoi-based CLI.
# All cache sizes are bytes. Decimal thresholds use exact integer percentages.
CACHE = {"icache": {"bytes": 131072, "ways": 8, "block_bytes": 64},
         "l1": {"bytes": 131072, "ways": 8, "block_bytes": 64, "latency_cycles": 3},
         "l2": {"bytes": 4194304, "ways": 8, "block_bytes": 64, "latency_cycles": 12},
         "llc": {"bytes": 33554432, "ways": 16, "block_bytes": 128, "latency_cycles": 50}}
DEFAULTS = {
    "retry_phase": 0, "core_branch_predictor": "perfect", "seed": 0,
    "memory_disambiguation": "ideal_disjoint",
    "core_history_policy": "resolved-prefix", "bfetch_training_policy": "retirement",
    "memory_cycles_per_block": 0, "warmup": "none", "window_size": 1024,
    "fetch_width": 16, "ldst_lanes": 8, "alu_lanes": 16, "bfetch_width": 4,
    "brtc_entries": 4096, "mht_entries": 2048, "pipeline_fill_latency": 10,
    **CACHE,
}
FIXED = {
    "fetch_max_branches": 16, "fetch_stop_at_indirect": True, "fetch_stop_at_taken": True,
    "fetch_model_icache": True, "perfect_indirect_predictor": True, "perfect_cache": False,
    "write_allocate": True, "l1_prefetch_fill_lru": False, "llc_prefetch_fill_lru": False,
    "main_memory_latency": 150, "default_exec_latency": 1, "fp_exec_latency": 3,
    "slow_alu_exec_latency": 4, "dispatch_queue_latency": 2, "bfetch_depth": 32,
    "bfetch_confidence_percent": 75, "bfetch_filter": True, "bfetch_filter_init": 2,
    "bfetch_filter_threshold": 3, "shadow_mode": 0, "vp_enable": False, "vp_perfect": False,
    "vp_track": 0, "misp_reduction_percent": 0, "epoch_size_instructions": 1000000,
    "print_epochs": False, "log_level": 0, "log_start_cycle": 0, "log_end_cycle": 0,
}


def effective_config(request, trace, build):
    required = {"prefetch", "predictor", "retry_period"}
    require(type(request) is dict and required <= set(request) <= required | set(DEFAULTS),
            "missing or unsupported requested parameter")
    eff = {**copy.deepcopy(DEFAULTS), **FIXED, **copy.deepcopy(request)}
    require(eff["prefetch"] in ("bfetch", "stride", "none"), "unknown prefetcher")
    if eff["prefetch"] == "bfetch":
        require(eff["predictor"] in build["capabilities"], "unsupported lookahead predictor")
    else:
        require(eff["predictor"] == "none" and eff["retry_period"] == 0, "inconsistent control")
    core = eff["core_branch_predictor"]
    eff["compiled_core_family"] = build["core_family"]
    require(core == "perfect" or (core in ("tage-sc-l", "runlts") and core == build["core_family"]),
            "unsupported core predictor")
    require(eff["core_history_policy"] in ("resolved-prefix", "cbp-fetch"), "unsupported history policy")
    require(eff["bfetch_training_policy"] in ("retirement", "resolved-prefix"), "unsupported B-Fetch training policy")
    require(eff["memory_disambiguation"] in ("ideal_disjoint", "conservative"), "unsupported disambiguation")
    if eff["core_history_policy"] == "cbp-fetch":
        require(eff["predictor"] in ("none", "tournament", "oracle") and eff["shadow_mode"] == 0,
                "fetch history cannot seed a realizable shared-core walk")
    uint(eff["retry_period"], "retry period")
    uint(eff["retry_phase"], "retry phase", high=max(0, eff["retry_period"] - 1))
    uint(eff["seed"], "random seed", high=0)
    uint(eff["memory_cycles_per_block"], "bandwidth", high=65535)
    for k in ["window_size", "fetch_width", "ldst_lanes", "alu_lanes", "bfetch_width",
              "brtc_entries", "mht_entries", "pipeline_fill_latency"]:
        uint(eff[k], k, 1, 65536)
    for k in ("brtc_entries", "mht_entries"):
        require(eff[k] & (eff[k] - 1) == 0, f"{k} must be power of two")
    for k, template in CACHE.items():
        cache = eff[k]
        keys(cache, template, k)
        for field, v in cache.items():
            uint(v, f"{k}.{field}", 1, 1 << 30)
            if field != "latency_cycles":
                require(v & (v - 1) == 0, f"{k}.{field} must be power of two")
        require(cache["bytes"] >= cache["ways"] * cache["block_bytes"], f"infeasible cache {k}")
        # This initial contract has no independent evidence for sub-block transfers.
        require(cache["block_bytes"] == template["block_bytes"], "unsupported cache line size")
    warmup = eff.pop("warmup")
    if warmup == "none":
        count = 0
    elif warmup == "half":
        count = trace["instructions"] // 2
    else:
        count = uint(warmup, "warmup", 1, trace["instructions"] - 1)
    eff["warmup_instructions"] = count
    eff["measurement_instructions"] = trace["instructions"] - count
    return eff


def _run(build, trace, request, purpose):
    run = {"purpose": purpose, "build": build, "trace": trace, "requested": request,
           "effective": effective_config(request, trace, build), "argv": ARGV, "report_schema": REPORT}
    return {"run_id": digest(run), **run}


def validate_run(run, *, executable=True):
    keys(run, ["run_id", "purpose", "build", "trace", "requested", "effective", "argv", "report_schema"], "run")
    validate_trace(run["trace"])
    if run["purpose"] in ("transport", "validation"):
        require(run["trace"]["name"] in SAMPLES, "local diagnostics require a bundled sample")
    validate_build(run["build"], run["purpose"], executable)
    expected = _run(run["build"], run["trace"], run["requested"], run["purpose"])
    # Python compares True equal to 1; match the canonical representation instead.
    require(canonical(run) == canonical(expected), "run identity, command or effective configuration mismatch")
    if executable and run["purpose"] == "architecture":
        require(run["run_id"] in APPROVED_BUILDS[digest(run["build"])], "architectural configuration or input unreviewed")


def make_plan(population, traces, configs, build, purpose="transport", *, executable=True):
    validate_build(build, purpose, executable)
    if purpose in ("transport", "validation"):
        require(population in ("sample-int", "samples"), "diagnostics are limited to bundled samples")
    refs = inventory(population)
    require(type(traces) is list and len(traces) == len(refs), "incorrect trace coverage")
    for t in traces:
        validate_trace(t)
    require({t["name"]: t["instructions"] for t in traces} == refs, "trace population or counts mismatch")
    if population not in ("samples", "sample-int"):
        from cohort import official_inventory
        roster = official_inventory()
        require(all(t["bytes"] == roster[t["name"]]["bytes"] for t in traces), "reference compressed size mismatch")
    require(len({t["sha256"] for t in traces}) == len(traces), "same trace bytes under multiple names")
    require(type(configs) is list and len(configs) > 0, "expected at least one configuration")
    traces = sorted(traces, key=lambda t: t["name"])
    configs = sorted(configs, key=canonical)
    runs = [_run(build, trace, cfg, purpose) for trace, cfg in itertools.product(traces, configs)]
    if executable and purpose == "architecture":
        approved = APPROVED_BUILDS[digest(build)]
        require(all(r["run_id"] in approved for r in runs), "architectural configuration or input unreviewed")
    require(len({(r["trace"]["name"], digest(r["effective"])) for r in runs}) == len(runs),
            "duplicate or equivalent configuration")
    matrix = {"population": population, "configs": configs, "traces": traces, "build": build, "purpose": purpose}
    plan = {"schema": PLAN, "matrix": matrix, "runs": sorted(runs, key=lambda r: r["run_id"])}
    return {"campaign_id": digest(plan), **plan}


def validate_plan(plan, *, executable=True):
    keys(plan, ["schema", "campaign_id", "matrix", "runs"], "plan")
    m = plan["matrix"]
    keys(m, ["population", "configs", "traces", "build", "purpose"], "matrix")
    expected = make_plan(m["population"], m["traces"], m["configs"], m["build"], m["purpose"],
                         executable=executable)
    require(canonical(plan) == canonical(expected), "plan identity, ordering or expected coverage mismatch")


def load_plan(path, *, executable=True):
    plan = read_json(path)
    validate_plan(plan, executable=executable)
    return plan


def git(repo, *args):
    return subprocess.check_output(["git", "-C", str(repo), *args], text=True).strip()


def demo_build(assets, fixture=None):
    source = HERE / "fixtures/simulator.py"
    fixture = Path(fixture) if fixture is not None else source
    sha, size = stage(fixture, assets)
    stock_fixture = fixture.resolve() == source.resolve()
    recipe = (["copy", "remediation/campaign/fixtures/simulator.py"] if stock_fixture
              else ["copy-controlled-test-script", sha])
    revision = git(REPO, "rev-parse", "HEAD")
    return {"source_revision": revision, "source_tree": git(REPO, "rev-parse", revision + "^{tree}"),
            "clean": stock_fixture and not bool(git(REPO, "status", "--porcelain", "--untracked-files=all")),
            "sha256": sha, "bytes": size, "recipe": recipe,
            "toolchain": {"language": "Python 3", "planner": platform.python_version()},
            "dependencies": {"runtime": "python3 with stdlib and zlib"},
            "target": "portable-python3", "linkage": "interpreted",
            "capabilities": ["oracle"], "core_family": "transport-fixture", "gate_evidence": {}}


def collect_traces(root, population, assets):
    root = Path(root).resolve(strict=True)
    result = []
    for name, count in inventory(population).items():
        source = (root / name).resolve(strict=True)
        require(source.is_relative_to(root), f"trace outside supplied root: {name}")
        sha, size = stage(source, assets)
        result.append({"name": name, "instructions": count, "sha256": sha, "bytes": size})
    return result


def training_inventory(root):
    """First independent campus copy. Pin the returned declaration before planning."""
    from cohort import official_inventory
    roster = official_inventory()
    rows = []
    root = Path(root).resolve(strict=True)
    for name in sorted(roster):
        path = (root / name).resolve(strict=True)
        require(path.is_relative_to(root), "input outside corpus")
        size = path.stat().st_size
        require(size == roster[name]["bytes"], f"reference compressed size mismatch: {name}")
        rows.append({"name": name, "instructions": roster[name]["instructions"],
                     "bytes": size, "sha256": sha256_file(path)})
    return {"schema": "bfetch-campus-inventory-v1", "traces": rows}


def check_inventory(frozen, population, staged):
    from cohort import official_inventory
    keys(frozen, ["schema", "traces"], "inventory")
    require(frozen["schema"] == "bfetch-campus-inventory-v1", "unknown inventory schema")
    roster = official_inventory()
    rows = frozen["traces"]
    require(type(rows) is list and len(rows) == len(roster), "incomplete reference inventory")
    for row in rows:
        validate_trace(row)
    require({r["name"]: (r["instructions"], r["bytes"]) for r in rows} ==
            {n: (r["instructions"], r["bytes"]) for n, r in roster.items()}, "wrong inventory population")
    require(len({r["sha256"] for r in rows}) == len(rows), "duplicate corpus bytes")
    wanted = inventory(population)
    require(sorted((r for r in rows if r["name"] in wanted), key=lambda r: r["name"])
            == sorted(staged, key=lambda r: r["name"]), "staged inputs differ from frozen campus inventory")


def cli():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    demo = sub.add_parser("demo", help="construct a transport-only controlled-worker plan")
    demo.add_argument("--smoke", action="store_true")
    full = sub.add_parser("plan", help="freeze an architectural draft from campus assets")
    for p in (demo, full):
        p.add_argument("--assets", type=Path, required=True)
        p.add_argument("--out", type=Path, required=True)
    full.add_argument("--population", choices=["training105", "selected16", "complement89", "pilot2", "samples", "sample-int"],
                      required=True)
    for name in ("traces", "configs", "build"):
        full.add_argument("--" + name, type=Path, required=True)
    full.add_argument("--purpose", choices=["architecture", "validation"], default="architecture",
                      help="validation is limited to the two immutable bundled traces")
    full.add_argument("--inventory", type=Path, help="frozen campus training inventory")
    create_inventory = sub.add_parser("inventory", help="hash the complete campus training roster")
    create_inventory.add_argument("--traces", type=Path, required=True)
    create_inventory.add_argument("--out", type=Path, required=True)
    check = sub.add_parser("check")
    check.add_argument("plan", type=Path)
    check.add_argument("--expect-id", help="pin the campaign ID from independent registration")
    check.add_argument("--draft", action="store_true", help="allow review of a gated architecture draft")
    a = parser.parse_args()
    if a.command == "inventory":
        frozen = training_inventory(a.traces)
        publish_json(a.out, frozen)
        print(f"{sha256_file(a.out)}  {len(frozen['traces'])} input files")
        return
    if a.command == "check":
        plan = load_plan(a.plan, executable=not a.draft)
        if a.expect_id is not None:
            hexdigest(a.expect_id, 64, "expected campaign ID")
            require(plan["campaign_id"] == a.expect_id, "registered campaign ID mismatch")
    elif a.command == "demo":
        population = "sample-int" if a.smoke else "samples"
        configs = [{"prefetch": "bfetch", "predictor": "oracle", "retry_period": p} for p in (0, 64)]
        if not a.smoke:
            configs.extend({"prefetch": p, "predictor": "none", "retry_period": 0} for p in ("none", "stride"))
        build = demo_build(a.assets)
        traces = collect_traces(REPO / "cbp2025/sample_traces", population, a.assets)
        plan = make_plan(population, traces, configs, build)
        publish_json(a.out, plan)
    else:
        build = read_json(a.build)
        validate_build(build, a.purpose, executable=False)
        if a.purpose == "validation":
            require(a.population in ("sample-int", "samples"), "validation is limited to bundled samples")
        binary = a.assets / build["sha256"]
        require(binary.stat().st_size == build["bytes"] and sha256_file(binary) == build["sha256"],
                "build binary absent or corrupt in asset store")
        configs = read_json(a.configs)
        refs = inventory(a.population)
        require(type(configs) is list and configs, "expected at least one configuration")
        # Reject bad knobs and unreviewed corpus declarations before staging gigabytes.
        for count in set(refs.values()):
            for config in configs:
                effective_config(config, {"instructions": count}, build)
        frozen = None
        if a.population not in ("samples", "sample-int"):
            require(a.inventory is not None, "training plans require a frozen --inventory")
            frozen = read_json(a.inventory)
        traces = collect_traces(a.traces, a.population, a.assets)
        if frozen is not None:
            check_inventory(frozen, a.population, traces)
        plan = make_plan(a.population, traces, configs, build, a.purpose, executable=False)
        publish_json(a.out, plan)
    print(f"{plan['campaign_id']}  {len(plan['runs'])} expected runs")


if __name__ == "__main__":
    try:
        cli()
    except (ValueError, OSError, subprocess.CalledProcessError) as err:
        sys.exit(str(err))
