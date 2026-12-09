"""Build four pinned simulator variants and check controlled full-simulator cases."""
import argparse
import csv
import gzip
import hashlib
import io
import json
import platform
import re
import subprocess
import sys
import tarfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BASE = "1700180f864a2bc9a36183a3c2252bf6605d7f79"
REVISED = "2e66acc75fe64261ed25cd164c0432658b31a84f"
BUILDS = {"baseline": BASE, "revised": REVISED, "observer": REVISED, "fence": REVISED}


def run(argv, **kwargs):
    return subprocess.run(argv, check=True, **kwargs)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare(work):
    for name, sha in BUILDS.items():
        directory = work / name
        directory.mkdir()
        archive = run(["git", "archive", sha, "cbp2025"], cwd=ROOT, stdout=subprocess.PIPE)
        with tarfile.open(fileobj=io.BytesIO(archive.stdout)) as tar:
            tar.extractall(directory, filter="data")
        source = directory / "cbp2025"
        patch = {"observer": "observe-feedback.py", "fence": "defer-feedback.py"}.get(name)
        if patch:
            run([sys.executable, HERE / patch, source])
        with (work / f"build-{name}.log").open("w") as out:
            run(["make", "-C", source, "-j2", "cbp"], stdout=out, stderr=subprocess.STDOUT)


def counter(text, key):
    match = re.search(r"^\s*" + re.escape(key) + r"\s*[:=]\s*(\d+)\s*$", text, re.MULTILINE)
    if not match:
        raise ValueError(f"missing simulator counter {key!r}")
    return int(match.group(1))


def case_args(trace, period, extra_knobs, mem_cycles):
    knobs = [f"probe={period}", *extra_knobs]
    return ["-b", "-N", "-B", "tournament", "-L", "1", "-F", "1,1,1,1,0",
            "-w", "16", "-D", f"9,1,64,1,12,2,64,3,14,4,64,8,{mem_cycles}",
            "-K", ",".join(knobs), trace + ".gz"]


def replay(markers):
    # The compact trace contains exactly one static load. All three cells start
    # at 2, get identical updates and cross threshold 3 precisely at cell value 1.
    chronological = sorted((int(line.split()[1]), order, int(line.split()[3]))
                           for order, line in enumerate(markers.splitlines()) if line.startswith("F "))
    feedback = []
    scheduled_gate_differences = 0
    candidates = 0
    early_crossings = []
    for line in markers.splitlines():
        kind, *data = line.split()
        cycle, pc, *fields = map(int, data)
        assert pc == 0x1020, line
        if kind == "F":
            useful, probe = fields
            feedback.append((cycle, useful, probe))
            continue
        assert kind == "C"
        candidates += 1
        [actual] = fields
        host_score = visible_score = 2
        for time, useful, _ in feedback:
            delta = 1 if useful else -1
            host_score = max(0, min(7, host_score + delta))
            if time <= cycle:
                visible_score = max(0, min(7, visible_score + delta))
        assert bool(host_score) == bool(actual)
        scheduled_score = 2
        for time, _, useful in chronological:
            if time > cycle:
                break
            scheduled_score = max(0, min(7, scheduled_score + (1 if useful else -1)))
        scheduled_gate_differences += bool(scheduled_score) != bool(host_score)
        if bool(host_score) != bool(visible_score):
            early_crossings.append(dict(candidate=cycle, after_host=host_score, after_visible=visible_score,
                                        all_accesses_by_cycle=scheduled_score,
                                        later_accesses=[f for f in feedback if f[0] > cycle]))
    return dict(candidates=candidates, feedback=len(feedback), differing_gates=len(early_crossings),
                differing_from_sorted_complete_stream=scheduled_gate_differences,
                examples=early_crossings[:3])


def collect(work, output):
    output.mkdir(parents=True, exist_ok=True)
    binaries = {name: work / name / "cbp2025" / "cbp" for name in BUILDS}
    traces = {}
    for name in ["change-then-stable", "always-changing", "always-stable", "compact"]:
        trace = work / (name + ".gz")
        flags = ["--compact"] if name == "compact" else ["--phase", name]
        run([sys.executable, HERE / "make-trace.py", *flags, trace])
        traces[name] = {"gzip_sha256": digest(trace),
                        "decoded_sha256": hashlib.sha256(gzip.decompress(trace.read_bytes())).hexdigest()}

    metadata = dict(builds=BUILDS, binary_sha256={k: digest(v) for k, v in binaries.items()},
                    traces=traces, python=platform.python_version(), platform=platform.platform(),
                    compiler=run(["g++", "--version"], capture_output=True, text=True).stdout.splitlines()[0],
                    arch_flags="-O3 -std=c++17 (Makefiles)", seed="deterministic generated sequence, no seed option",
                    patches={s: digest(HERE / s) for s in ("observe-feedback.py", "defer-feedback.py", "make-trace.py")})
    cases = []
    for trace in ("change-then-stable", "compact"):
        for n in (0, 1, 7, 64):
            variants = list(BUILDS) if trace == "compact" else ["baseline", "revised", "fence"]
            cases.append((trace, n, [], 40, variants))
    for trace in ("always-changing", "always-stable"):
        cases.append((trace, 64, [], 40, ["baseline", "revised"]))
    for latency in (1, 40):
        cases.append(("always-stable", 1, ["filterinit=0", "filterthr=22"], latency, ["baseline", "revised"]))
    for n in (0, 64):
        cases.append(("change-then-stable", n, ["filter=0"], 40, ["baseline", "revised"]))

    header = ["trace", "period", "knobs", "memory_latency", "variant", "instructions", "cycles", "total_issued",
              "eligible", "issued", "useful", "late_all", "unused", "reopen", "later"]
    rows = []
    checked = {}
    replays = {}
    with (output / "runs.jsonl.gz").open("wb") as raw, gzip.GzipFile(filename="", fileobj=raw, mode="wb", mtime=0) as gz:
        gz.write((json.dumps(metadata) + "\n").encode())
        for trace, period, knobs, latency, variants in cases:
            argv = case_args(trace, period, knobs, latency)
            case_outputs = {}
            for variant in variants:
                # Preserve each invocation. Repeat revised and closed-loop sensitivity cases in
                # independent processes. Cross-check observer stdout against original stdout.
                repeats = 2 if variant in ("revised", "fence") else 1
                for attempt in range(1, repeats + 1):
                    result = run([binaries[variant], *argv], cwd=work, capture_output=True, text=True)
                    assert not result.stderr or variant == "observer"
                    text = result.stdout
                    rec = dict(binary=variant, argv=argv, repeat=attempt, returncode=result.returncode,
                               stdout=text, stderr=result.stderr)
                    gz.write((json.dumps(rec) + "\n").encode())
                    if attempt == 2:
                        assert text == case_outputs[variant]
                    case_outputs[variant] = text
                    if variant == "observer":
                        replays[str(period)] = replay(result.stderr)
                inst = counter(text, "instructions")
                assert inst == (1802 if trace == "compact" else 10082)
                old = variant == "baseline"
                values = [counter(text, key) if not old else "" for key in [
                    "Retry eligible", "Retry issued", "Retry useful", "Retry unused evictions",
                    "Retry blocked to allowed", "Retry recovered PCs later allowed"]]
                eligible, issued, useful, unused, reopen, later = values
                row = [trace, period, ",".join(knobs), latency, variant, inst, counter(text, "cycles"),
                       counter(text, "Prefetches issued"), eligible, issued, useful,
                       counter(text, "pf late"), unused, reopen, later]
                rows.append(row)
                checked[(trace, period, tuple(knobs), latency, variant)] = dict(zip(header, row))
            historical = "".join(l for l in case_outputs["revised"].splitlines(True) if not l.startswith("Retry "))
            assert case_outputs["baseline"] == historical
            if "observer" in variants:
                assert case_outputs["observer"] == case_outputs["revised"]
    with (output / "results.csv").open("w", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)
    (output / "timing.json").write_text(json.dumps(replays, indent=2) + "\n")

    def result(trace, n, knobs=(), latency=40, variant="revised"):
        return checked[(trace, n, knobs, latency, variant)]
    good = result("change-then-stable", 64)
    assert (good["eligible"], good["issued"], good["useful"], good["unused"], good["later"]) == (2, 2, 1, 1, 1)
    assert good["cycles"] < result("change-then-stable", 0)["cycles"]
    assert result("always-changing", 64)["useful"] == 0
    assert result("always-stable", 64)["eligible"] == 0
    for n in (0, 64):
        assert result("change-then-stable", n, ("filter=0",))["eligible"] == 0
    knobs = ("filterinit=0", "filterthr=22")
    for latency in (1, 40):
        all_probes = result("always-stable", 1, knobs, latency)
        assert all_probes["total_issued"] == all_probes["issued"] == all_probes["useful"] == 178
        assert all_probes["late_all"] == (178 if latency == 40 else 0)
    assert replays["1"]["differing_gates"] > 0
    assert result("compact", 7, variant="fence")["cycles"] != result("compact", 7)["cycles"]
    print(f"PASS {len(cases)} full-report baseline/revised pairs and {len(rows)} distinct build/case combinations")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path, help="empty scratch directory for builds and generated traces")
    parser.add_argument("output", type=Path, help="destination for compact verification outputs")
    parser.add_argument("--reuse-builds", action="store_true", help="reuse previously built scratch binaries")
    args = parser.parse_args()
    if not __debug__:
        parser.error("run with Python assertions enabled")
    work = args.work.resolve()
    work.mkdir(parents=True, exist_ok=True)
    if not args.reuse_builds:
        prepare(work)
    collect(work, args.output.resolve())
