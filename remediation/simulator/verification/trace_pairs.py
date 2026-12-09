"""Run a fixed, local full-simulator regression on a clean, committed source tree."""
import argparse
import csv
import gzip
import hashlib
import io
import json
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
START = "0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb"
GENERATE = ROOT / "audit/simulation/make-trace.py"
GEOMETRY = "brtc=4096,mht=2048,width=4"
COUNTS = dict(int=997301, fp=997741, stable=10082, compact=1802, changing=10082)
METRICS = (
    "cycles", "CycWP", "Prefetches issued", "Retry eligible", "Retry issued",
    "Retry L1 redundant", "Retry memory requests", "Retry memory wait cycles",
    "Retry useful", "Retry unused evictions", "Retry blocked to allowed",
    "Retry recovered PCs later allowed",
)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def safe_extract(rev, work):
    # Only committed inputs. No installed executable, object or dependency files.
    archive = git("archive", rev, "cbp2025")
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        tar.extractall(work, filter="data")
    source = work / "cbp2025"
    assert not list(source.rglob("*.o")) and not (source / "cbp").exists()
    return source


def build(source, extra=()):
    args = ["make", "-C", str(source), "-j2", *extra, "cbp"]
    run = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if run.returncode:
        raise RuntimeError(run.stdout)
    binary = source / "cbp"
    return binary, dict(argv=args, log=run.stdout, binary_sha256=digest(binary.read_bytes()),
                        elf=subprocess.check_output(["file", "-b", binary], text=True).strip())


def prepare_inputs(work, source):
    paths = {}
    for name in ("int", "fp"):
        src = source / f"sample_traces/{name}/sample_{name}_trace.gz"
        paths[name] = work / f"{name}.gz"
        shutil.copyfile(src, paths[name])
    for name, flags in (("stable", []), ("compact", ["--compact"]),
                        ("changing", ["--phase", "always-changing"])):
        paths[name] = work / f"{name}.gz"
        subprocess.run([sys.executable, GENERATE, paths[name], *flags], check=True)
    return {k: dict(gzip_sha256=digest(p.read_bytes()),
                    decoded_sha256=digest(gzip.decompress(p.read_bytes())))
            for k, p in paths.items()}


def cases():
    # Modes with no -b exercise the real core branch predictor and redirect cost.
    for trace in ("int", "fp"):
        for label, flags in (
            ("oracle-perfect", ["-b", "-N", "-B", "oracle"]),
            ("tage-real", ["-N", "-B", "core"]),
            ("tage-stride-W20-real", ["-P", "-B", "core", "-W", "20"]),
        ):
            for period in (0, 64):
                yield trace, label, period, [*flags, "-K", f"{GEOMETRY},probe={period}"]
        yield trace, "no-prefetch-real", 0, ["-N"]
    # Same single-owner compact future-feedback and change-then-stable positive
    # control geometries as audit/simulation. 'stable' changes before iter 100.
    for trace in ("stable", "compact", "changing"):
        for period in ((0, 1, 64) if trace == "compact" else (0, 64)):
            yield trace, "loop", period, ["-b", "-N", "-B", "tournament", "-L", "1",
                "-F", "1,1,1,1,0", "-w", "16", "-D", "9,1,64,1,12,2,64,3,14,4,64,8,40",
                "-K", f"probe={period}"]


def counter(stdout, name):
    values = re.findall(r"^" + re.escape(name) + r"\s*[:=]\s*(\d+)\s*$", stdout, re.M)
    if len(values) != 1:
        raise ValueError(f"expected one {name!r} field, saw {values}")
    return int(values[0])


def check(row):
    trace, label, period = row["case"]
    stdout = row["stdout"]
    assert row["exit_code"] == 0 and not row["stderr"], (row["case"], row["stderr"])
    assert stdout.splitlines().count("EOF") == 1 and counter(stdout, "instructions") == COUNTS[trace]
    assert counter(stdout, "PERFECT_BRANCH_PRED") == ("-b" in row["argv"])
    assert counter(stdout, "STRIDE Prefetcher") == ("-P" in row["argv"])
    if label == "no-prefetch-real":
        assert counter(stdout, "BFETCH") == 0
        return
    assert counter(stdout, "BFETCH") == 1 and counter(stdout, "BFETCH_PROBE_PERIOD") == period
    blocked = counter(stdout, "Retry blocked candidates")
    eligible = counter(stdout, "Retry eligible")
    assert eligible == (blocked // period if period else 0)
    assert counter(stdout, "Retry opportunities") == (blocked if period else 0)
    assert counter(stdout, "Retry issued") <= eligible
    if not period:
        for key in METRICS[3:]:
            assert counter(stdout, key) == 0, key


def conservation(stdout):
    def n(name):
        return counter(stdout, "Retry " + name)
    assert n("eligible") == sum(n(f) for f in
        ("recent duplicates", "queue duplicates", "queue full", "queued"))
    assert n("queued") == sum(n(f) for f in
        ("issued", "expired", "queue occupancy at measurement end"))
    assert n("issued") == sum(n(f) for f in
        ("useful", "unused evictions", "L1 redundant", "L1 unresolved resident",
         "L1 unresolved pending", "L1 unresolved lookup", "L1 undelivered feedback"))


def collect(revision, output):
    rev = git("rev-parse", revision + "^{commit}").decode().strip()
    meta = dict(revision=rev, source_tree=git("rev-parse", rev + ":cbp2025").decode().strip(),
                compiler=subprocess.check_output(["g++", "--version"], text=True).splitlines()[0],
                make=subprocess.check_output(["make", "--version"], text=True).splitlines()[0],
                python=platform.python_version(), platform=platform.platform(),
                generator_sha256=digest(GENERATE.read_bytes()), seed="deterministic trace, no simulator seed override")
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        source = safe_extract(rev, work)
        binary, meta["build"] = build(source)
        meta["inputs"] = prepare_inputs(work, source)
        def run(case):
            trace, label, period, flags = case
            argv = [*flags, trace + ".gz"]
            records = []
            for repeat in (1, 2):
                p = subprocess.run([binary, *argv], cwd=work, capture_output=True, text=True)
                row = dict(case=[trace, label, period], repeat=repeat, argv=argv,
                           stdout=p.stdout, stderr=p.stderr, exit_code=p.returncode)
                check(row)
                records.append(row)
            if records[0]["stdout"] != records[1]["stdout"]:
                raise ValueError(f"stdout differs on identical {case}")
            return records
        with ThreadPoolExecutor(2) as pool:
            rows = [r for pair in pool.map(run, cases()) for r in pair]
        assert digest(binary.read_bytes()) == meta["build"]["binary_sha256"]
    with output.open("xb") as f:
        f.write(gzip.compress(("\n".join(map(json.dumps, [meta, *rows])) + "\n").encode(), mtime=0))
    print(f"{len(rows)} full reports. ELF {meta['build']['binary_sha256']}")


def read(path):
    with gzip.open(path, "rt") as f:
        meta = json.loads(next(f))
        rows = [json.loads(line) for line in f]
    expected = {((t, m, n), i): [*flags, t + ".gz"] for t, m, n, flags in cases() for i in (1, 2)}
    assert len(rows) == len(expected)
    unique = {}
    seen = set()
    for row in rows:
        case = tuple(row["case"])
        key = case, row["repeat"]
        assert key not in seen and expected[key] == row["argv"], key
        seen.add(key)
        check(row)
        if case in unique:
            assert unique[case] == row["stdout"]
        unique[case] = row["stdout"]
    assert seen == expected.keys()
    return meta, unique


def compare(baseline, corrected):
    before, old = read(baseline)
    after, new = read(corrected)
    assert before["revision"] == START and before["inputs"] == after["inputs"]
    assert before["source_tree"] != after["source_tree"] and old.keys() == new.keys()
    for case, stdout in new.items():
        if case[1] != "no-prefetch-real":
            conservation(stdout)
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(["input", "mode", "period", "build", *METRICS])
    for case in old:
        for label, rows in (("checkpoint", old), ("corrected", new)):
            count = 2 if case[1] == "no-prefetch-real" else len(METRICS)
            writer.writerow([*case, label, *(counter(rows[case], k) for k in METRICS[:count]),
                             *([""] * (len(METRICS) - count))])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    collect_cli = sub.add_parser("collect")
    collect_cli.add_argument("revision", help="committed revision to clean build")
    collect_cli.add_argument("output", type=Path)
    compare_cli = sub.add_parser("compare")
    compare_cli.add_argument("baseline", type=Path)
    compare_cli.add_argument("corrected", type=Path)
    args = parser.parse_args()
    if not __debug__:
        parser.error("Python assertions are required")
    if args.action == "collect":
        collect(args.revision, args.output)
    else:
        compare(args.baseline, args.corrected)
