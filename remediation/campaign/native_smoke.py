#!/usr/bin/env python3
"""Fixed two-arm native transport control, independent of the architectural campaign."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile

SOURCE = "0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb"
TRACE = "sample_int_trace.gz"
TRACE_SHA = "b0f1389085ff737b813b58e03950e45060df29e58cf1433b07f9556800edd810"
GOLD = {0: "e1bb95afc884696e930aafdcfa10144611f2a68131cd70584557cb5434c9a03f",
        64: "08facf63b71fb7a25a421b2a0c1f792ddec627f13bcddac8be6dc572bcbb4783"}
EMPTY = hashlib.sha256(b"").hexdigest()
INPUTS = ("cbp-static", TRACE, "native_smoke.py", "smoke_manifest.json")
OUTPUTS = ("p0.stdout", "p0.stderr", "p64.stdout", "p64.stderr", "receipt.json")
PREFIX = ["./cbp-static", "-b", "-N", "-B", "core", "-K"]
COMPILE = ["make", "-j2", "cond_branch_predictor_interface.o", "my_cond_branch_predictor.o", "lib"]
LINK = ["g++", "-static", "-o", "cbp-static", "cond_branch_predictor_interface.o",
        "my_cond_branch_predictor.o", "lib/libcbp.a", "-lz"]


def command(period):
    return [*PREFIX, f"brtc=4096,mht=2048,width=4,probe={period}", TRACE]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, obj):
    with path.open("x", encoding="utf8") as output:
        json.dump(obj, output, sort_keys=True, indent=2)
        output.write("\n")


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def prepare(stage):
    repo = Path(__file__).resolve().parents[2]
    stage.mkdir()
    with tempfile.TemporaryDirectory() as tmp:
        source = Path(tmp) / "cbp2025"
        # Export the immutable source to prevent stale local objects or flags.
        archive = Path(tmp) / "source.tar"
        subprocess.run(["git", "archive", "-o", archive, SOURCE, "cbp2025"], cwd=repo, check=True)
        subprocess.run(["tar", "xf", archive], cwd=tmp, check=True)
        env = {"PATH": os.environ["PATH"], "LC_ALL": "C"}
        with (stage / "build.log").open("xb") as log:
            for cmd in (COMPILE, LINK):
                subprocess.run(cmd, cwd=source, env=env, stdout=log, stderr=subprocess.STDOUT, check=True)
        shutil.copy2(source / "cbp-static", stage / "cbp-static")
        shutil.copy2(source / "sample_traces/int" / TRACE, stage / TRACE)
    elf = stage / "cbp-static"
    elf_info = subprocess.check_output(["readelf", "-lhWd", elf], text=True, env=env)
    require("Advanced Micro Devices X86-64" in elf_info and "INTERP" not in elf_info and
            "(NEEDED)" not in elf_info, "expected static Linux x86-64 binary")
    require(sha(stage / TRACE) == TRACE_SHA, "bundled sample digest differs from audit")
    shutil.copy2(Path(__file__), stage / "native_smoke.py")
    (stage / "native_smoke.py").chmod(0o755)
    archives = {}
    for archive_name in ("libz.a", "libstdc++.a", "libc.a", "libgcc.a"):
        path = Path(subprocess.check_output(["g++", "-print-file-name=" + archive_name], text=True).strip())
        archives[archive_name] = sha(path)
    save(stage / "smoke_manifest.json", {
        "purpose": "native-transport-only-v1", "source_revision": SOURCE, "source": "clean git archive",
        "build_commands": [COMPILE, LINK], "build_log": sha(stage / "build.log"),
        "compiler": subprocess.check_output(["g++", "--version"], text=True).splitlines()[0],
        "linker": subprocess.check_output(["ld", "--version"], text=True).splitlines()[0],
        "archive_sha256": archives, "host": platform.platform(),
        "elf_sha256": sha(elf), "trace_sha256": TRACE_SHA, "worker_sha256": sha(stage / "native_smoke.py"),
        "argv": [command(p) for p in GOLD], "stdout_sha256": [GOLD[p] for p in GOLD],
        "instructions": 997301, "measurement": "complete legacy report including full input",
    })
    remaps = ";".join(f"{name}=chtc-$(ClusterId).$(ProcId)-{name}" for name in OUTPUTS)
    (stage / "native-smoke.sub").write_text(f"""universe = vanilla
executable = native_smoke.py
arguments = worker
should_transfer_files = YES
when_to_transfer_output = ON_EXIT
transfer_input_files = cbp-static,{TRACE},smoke_manifest.json
transfer_output_files = {','.join(OUTPUTS)}
transfer_output_remaps = "{remaps}"
requirements = (TARGET.Arch == "X86_64") && (TARGET.OpSys == "LINUX")
request_cpus = 1
request_memory = 128MB
request_disk = 32MB
output = worker.$(ClusterId).$(ProcId).out
error = worker.$(ClusterId).$(ProcId).err
log = events.$(ClusterId).log
queue 1
""")


def verify_inputs(directory, worker):
    manifest = json.loads((directory / "smoke_manifest.json").read_text())
    require(manifest["purpose"] == "native-transport-only-v1" and manifest["source_revision"] == SOURCE
            and manifest["argv"] == [command(p) for p in GOLD], "wrong smoke purpose/source/command")
    require(sha(directory / TRACE) == manifest["trace_sha256"] == TRACE_SHA and
            sha(directory / "cbp-static") == manifest["elf_sha256"] and
            sha(worker) == manifest["worker_sha256"], "transport input digest mismatch")
    return manifest


def worker():
    base = Path.cwd()
    verify_inputs(base, Path(__file__))
    commands = []
    for period in GOLD:
        with open(f"p{period}.stdout", "xb") as out, open(f"p{period}.stderr", "xb") as err:
            run = subprocess.run(command(period), stdout=out, stderr=err, timeout=180)
        commands.append({"argv": command(period), "exit_code": run.returncode})
    save(base / "receipt.json", {"manifest_sha256": sha(base / "smoke_manifest.json"), "runs": commands})
    verify_outputs(base, "")


def verify_outputs(base, prefix):
    receipt = json.loads((base / (prefix + "receipt.json")).read_text())
    require(receipt == {"manifest_sha256": sha(base / "smoke_manifest.json"),
                        "runs": [{"argv": command(p), "exit_code": 0} for p in GOLD]}, "wrong receipt")
    for period, expected in GOLD.items():
        require(sha(base / f"{prefix}p{period}.stdout") == expected and
                sha(base / f"{prefix}p{period}.stderr") == EMPTY, f"p{period} raw streams differ from audit")


def replay(stage):
    # Simulate transfer into an empty directory with only files available to the execute point.
    with tempfile.TemporaryDirectory() as tmp:
        sandbox = Path(tmp)
        for name in INPUTS:
            shutil.copy2(stage / name, sandbox / name)
        subprocess.run(["./native_smoke.py", "worker"], cwd=sandbox, check=True)
        for name in OUTPUTS:
            with (stage / ("local-" + name)).open("xb") as out:
                out.write((sandbox / name).read_bytes())
    verify_outputs(stage, "local-")


def check(stage, backend, job):
    verify_inputs(stage, stage / "native_smoke.py")
    if backend == "local":
        require(job is None, "--job applies to CHTC")
        verify_outputs(stage, "local-")
        return
    require(job and re.fullmatch(r"[1-9][0-9]*\.0", job), "pass --job CLUSTER.0 from this submission")
    cluster = job.split(".")[0]
    event = (stage / f"events.{cluster}.log").read_text()
    # Match exactly one terminal record for the requested process and its actual exit disposition.
    headers = re.findall(r"^005 \((\d+)\.(\d+)\.(\d+)\).*?\n([^\n]+)", event, re.M)
    terminal = [line for c, p, sub, line in headers if (int(c), int(p), int(sub)) == (int(cluster), 0, 0)]
    require(len(terminal) == 1 and re.fullmatch(r"\s*\(1\) Normal termination \(return value 0\)\s*", terminal[0]),
            "missing successful normal termination in scheduler log")
    verify_outputs(stage, "chtc-" + job + "-")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(required=True, dest="action")
    for name in ("prepare", "replay", "check"):
        cmd = sub.add_parser(name)
        cmd.add_argument("stage", type=Path)
        if name == "check":
            cmd.add_argument("--backend", required=True, choices=["local", "chtc"])
            cmd.add_argument("--job")
    sub.add_parser("worker")
    args = parser.parse_args()
    if args.action == "worker":
        worker()
    elif args.action == "prepare":
        prepare(args.stage.resolve())
    elif args.action == "replay":
        replay(args.stage.resolve())
    else:
        check(args.stage.resolve(), args.backend, args.job)
    print(f"PASS native transport {args.action}")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        sys.exit(f"native transport failed: {exc}")
