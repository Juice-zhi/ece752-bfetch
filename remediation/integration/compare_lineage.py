#!/usr/bin/env python3
"""Compare immutable simulator revisions on identical bundled and directed inputs."""
import argparse
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[2]
UPSTREAM = "607496629452740887dc1b90a46834cc90dda1e0"
PROJECT = "9dd961f14ff42f6145f684d0d5489df379c98d49"
SIMULATOR = "403c777bc8640887124c3c8fabfff32e1ca5c812"
PREDICTOR = "56e8f2f00260ca076271dff1f4c7c1d7161f9e64"
CAMPAIGN = "cf91cf582542281e1ce7fb59e78f830dd9eda29c"
FORENSIC = "129efc06c51f850f8d52c5d67d4b88dc4ad24e62"
ENV = {"PATH": os.environ["PATH"], "LC_ALL": "C"}
CASES = {"int": 997301, "fp": 997741}


def capture(argv, cwd=None):
    return subprocess.run(argv, cwd=cwd, env=ENV, capture_output=True, check=True)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def git(repo, *args):
    return capture(["git", "-C", repo, *args]).stdout


def build(repo, revision, model, directory):
    archive_args = ["archive", "--format=tar", revision]
    if model != "upstream":
        archive_args.append("cbp2025")
    directory.mkdir()
    with tarfile.open(fileobj=io.BytesIO(git(repo, *archive_args))) as archive:
        archive.extractall(directory, filter="data")
    cwd = directory if model == "upstream" else directory / "cbp2025"
    build_args = ["make", "-j2", "cbp"]
    result = capture(build_args, cwd)
    exe = cwd / "cbp"
    return exe, dict(revision=revision, build_argv=build_args,
                     source_tree=git(repo, "rev-parse", revision + ("^{tree}" if model == "upstream" else ":cbp2025")).decode().strip(),
                     build_stdout=result.stdout.decode(), build_stderr=result.stderr.decode(),
                     sha256=digest(exe.read_bytes()))


def metric(stdout, name):
    values = re.findall(rf"^{name}\s*=\s*(\d+)\s*$", stdout, re.M)
    if len(values) != 1:
        raise ValueError(f"expected one {name}, got {values}")
    return int(values[0])


def run_case(exe, trace, flags, instructions):
    args = [*flags, trace.name]
    result = capture([exe, *args], trace.parent)
    stdout = result.stdout.decode()
    retired = metric(stdout, "instructions")
    if "EOF" not in stdout + result.stderr.decode():
        raise ValueError(f"{trace.name}: missing EOF")
    if retired != instructions:
        raise ValueError(f"{trace.name}: {retired} instructions, expected {instructions}")
    return dict(argv=args, exit=result.returncode, retired=retired, cycles=metric(stdout, "cycles"),
                stdout=stdout, stderr=result.stderr.decode())


def traces(directory):
    for name in CASES:
        record = f"cbp2025/sample_traces/{name}/sample_{name}_trace.gz"
        path = directory / (name + ".gz")
        path.write_bytes(git(ROOT, "show", f"{PROJECT}:{record}"))
        yield name, path, CASES[name], (("no-prefetch", ["-N"]), ("stride", []))
    dossier = runpy.run_path(str(ROOT / "forensic/operands/chains.py"))
    for name in ("slow_A", "slow_B", "slow_C", "independent"):
        payload = dossier["serialize"](*dossier["CASES"][name])
        path = directory / (name + ".gz")
        path.write_bytes(gzip.compress(payload, mtime=0))
        yield name, path, 32, (("ready-chain", ["-F", "16,16,0,0,0"]),)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--upstream", type=Path, help="local clone of ramisheikh/cbp2025")
    parser.add_argument("--integrated", help="full integrated project commit ID")
    parser.add_argument("--integrated-disambiguation", choices=["conservative", "ideal_disjoint"],
                        help="choose an explicit integrated memory policy; otherwise use the pinned CLI default")
    parser.add_argument("--models", nargs="+", choices=["upstream", "project", "integrated"],
                        default=["upstream", "project", "integrated"])
    parser.add_argument("--output", required=True, type=Path, help="new diagnostic JSON gzip")
    args = parser.parse_args()
    if "upstream" in args.models and not args.upstream:
        parser.error("--upstream is required for the upstream model")
    if "integrated" in args.models:
        if not re.fullmatch("[0-9a-f]{40}", args.integrated or ""):
            parser.error("--integrated must be an immutable full SHA")
        for pin in (SIMULATOR, PREDICTOR, CAMPAIGN, FORENSIC):
            git(ROOT, "merge-base", "--is-ancestor", pin, args.integrated)
    refs = {"upstream": (args.upstream, UPSTREAM), "project": (ROOT, PROJECT),
            "integrated": (ROOT, args.integrated)}
    evidence = dict(schema="bfetch-historical-comparison-v1", use="diagnostic",
                    window="cold start through last retirement (legacy whole-run counter)",
                    toolchain=capture(["g++", "--version"]).stdout.decode(),
                    environment=ENV, models={}, traces={})
    with tempfile.TemporaryDirectory(prefix="lineage-") as tmp:
        directory = Path(tmp)
        samples = list(traces(directory))
        for name, trace, count, _ in samples:
            compressed = trace.read_bytes()
            evidence["traces"][name] = dict(compressed_sha256=digest(compressed),
                                            decoded_sha256=digest(gzip.decompress(compressed)),
                                            expected_macroinstructions=count)
        for model in args.models:
            repo, revision = refs[model]
            exe, record = build(repo, revision, model, directory / model)
            runs = {}
            for name, trace, count, variants in samples:
                for mode, flags in variants:
                    if model == "upstream" and mode == "no-prefetch":
                        continue  # stride defaults on and this pristine CLI has no disable switch
                    if model == "integrated" and args.integrated_disambiguation:
                        flags = ["--memory-disambiguation", args.integrated_disambiguation, *flags]
                    row = run_case(exe, trace, flags, count)
                    if model == "integrated" and args.integrated_disambiguation:
                        line = "MEMORY_DISAMBIGUATION = " + args.integrated_disambiguation
                        if row["stdout"].splitlines().count(line) != 1:
                            raise ValueError("requested policy was not observed in the integrated model")
                    runs[name + "/" + mode] = row
            chains = [runs["slow_" + slot + "/ready-chain"]["cycles"] for slot in "ABC"]
            if model == "integrated":
                if len(set(chains)) != 1 or chains[0] <= runs["independent/ready-chain"]["cycles"]:
                    raise ValueError(f"integrated missed producer dependencies: {chains}")
            elif chains[0] <= max(chains[1:]):
                raise ValueError(f"historical dependency witness was not reproduced: {chains}")
            evidence["models"][model] = dict(**record, runs=runs)
            print(model, revision, {k: v["cycles"] for k, v in runs.items()}, flush=True)
    with args.output.open("xb") as output:
        output.write(gzip.compress(json.dumps(evidence, sort_keys=True).encode(), mtime=0))


if __name__ == "__main__":
    main()
