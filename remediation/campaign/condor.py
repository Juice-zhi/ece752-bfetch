"""Stage, expand, replay and collect independent vanilla HTCondor jobs."""
import argparse
from collections import defaultdict
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import uuid

import manifest
import runner


HERE = Path(__file__).resolve().parent
RUNTIME = "runtime/remediation/campaign"
WORKER = """#!/bin/sh
set -eu
umask 077
mkdir "$2"
export PYTHONDONTWRITEBYTECODE=1
exec python3 runtime/remediation/campaign/condor.py worker "$@"
"""


@contextmanager
def working_directory(path):
    previous = Path.cwd()
    try:
        os.chdir(path)
        yield
    finally:
        os.chdir(previous)


def positive(value):
    if int(value) < 1:
        raise argparse.ArgumentTypeError("expected a positive integer")
    return int(value)


def write_json(path, value):
    path.write_bytes(manifest.canonical(value) + b"\n")


def grouped(runs, size):
    buckets = defaultdict(list)
    for run in runs:
        buckets[(run["build"]["sha256"], run["trace"]["sha256"])].append(run)
    for key, bucket in sorted(buckets.items()):
        ordered = sorted(bucket, key=lambda run: run["run_id"])
        for i in range(0, len(ordered), size):
            yield key, ordered[i:i + size]


def submit_text(memory, disk, timeout, submission_id):
    return f"""universe = vanilla
executable = launch.sh
arguments = $(packet) returned-$(group)-$(ClusterId)-$(ProcId) {timeout}
+BfetchSubmissionId = "{submission_id}"
+BfetchPacket = "$(packet)"
request_cpus = 1
request_memory = {memory}MB
request_disk = {disk}MB
requirements = (TARGET.Arch == "X86_64") && (TARGET.OpSys == "LINUX")
should_transfer_files = YES
when_to_transfer_output = ON_EXIT
transfer_input_files = runtime,packets/$(packet),assets/$(binary),assets/$(trace)
transfer_output_files = returned-$(group)-$(ClusterId)-$(ProcId)
output = logs/$(ClusterId).$(ProcId).out
error = logs/$(ClusterId).$(ProcId).err
log = logs/$(ClusterId).events
queue group,packet,binary,trace from jobs.txt
"""


def copy_runtime(stage):
    module_dir = stage / RUNTIME
    module_dir.mkdir(parents=True)
    for name in ("condor.py", "runner.py", "manifest.py", "report.py", "cohort.py"):
        shutil.copyfile(HERE / name, module_dir / name)
    (module_dir / "fixtures").mkdir()
    shutil.copyfile(HERE / "fixtures/simulator.py", module_dir / "fixtures/simulator.py")
    ref = "cbp2025/reference_results_training_set.csv"
    destination = stage / "runtime" / ref
    destination.parent.mkdir()
    shutil.copyfile(HERE.parents[1] / ref, destination)
    (stage / "launch.sh").write_text(WORKER)
    (stage / "launch.sh").chmod(0o755)


def prepare(plan_path, assets, stage, size, memory, disk, timeout, resume):
    plan = manifest.load_plan(plan_path)
    runs = plan["runs"]
    if resume is not None:
        prior = runner.coverage(plan, resume, assets)
        if prior["unexpected"]:
            raise ValueError("unexpected run identities in resume store")
        runs = [r for r in runs if prior["states"][r["run_id"]] != "valid"]
    if not runs:
        raise ValueError("no pending jobs: inspect coverage of the existing results")
    # Exclusive creation. A partial stage has no ready.json and must be replaced
    # by a freshly named stage, preserving its contents for diagnosis.
    stage.mkdir()
    for name in ("assets", "packets", "logs"):
        (stage / name).mkdir()
    copy_runtime(stage)
    runtime_bytes = sum(p.stat().st_size for p in (stage / "runtime").rglob("*") if p.is_file())
    submission_id = uuid.uuid4().hex
    coordinates = []
    for index, ((binary, trace), batch) in enumerate(grouped(runs, size)):
        if binary == trace:
            raise ValueError("colliding binary and trace transfer basenames")
        group = f"g{index:06d}"
        for key, digest in (("build", binary), ("trace", trace)):
            dest = stage / "assets" / digest
            if not dest.exists():
                shutil.copyfile(assets / digest, dest)
                if manifest.sha256_file(dest) != digest or dest.stat().st_size != batch[0][key]["bytes"]:
                    raise ValueError(f"invalid {key} asset {digest}")
        # Input transfer + isolated simulator copy + working copy of runtime
        # metadata. Output growth, allocation granularity and headroom require
        # a profiled site-specific request above this hard lower bound.
        packet = {"schema": "bfetch-group-v1", "campaign_id": plan["campaign_id"],
                  "submission_id": submission_id, "group": group, "runs": batch}
        packet_tmp = stage / "packets" / "building"
        write_json(packet_tmp, packet)
        floor = (2 * (batch[0]["build"]["bytes"] + batch[0]["trace"]["bytes"])
                 + runtime_bytes + packet_tmp.stat().st_size + (stage / "launch.sh").stat().st_size)
        if floor >= disk * 1024**2:
            raise ValueError(f"{group}: scratch floor {floor} bytes exceeds disk budget")
        packet_file = manifest.sha256_file(packet_tmp) + ".json"
        packet_tmp.rename(stage / "packets" / packet_file)
        coordinates.append((group, packet_file, binary, trace))
    (stage / "jobs.txt").write_text("".join(" ".join(row) + "\n" for row in coordinates))
    (stage / "campaign.sub").write_text(submit_text(memory, disk, timeout, submission_id))
    write_json(stage / "plan.json", plan)
    # Anchor transfer files, job list, resources and code for later inspection.
    # Exclude returned files and scheduler logs, which arrive asynchronously.
    files = {str(p.relative_to(stage)): manifest.sha256_file(p)
             for p in sorted(stage.rglob("*")) if p.is_file() and p.parent != stage / "assets"}
    write_json(stage / "ready.json", {"schema": "bfetch-stage-v1", "files": files,
               "submission_id": submission_id, "memory_mib": memory, "disk_mib": disk, "timeout": timeout,
               "expected_groups": len(coordinates), "pending_runs": len(runs)})
    return {"campaign_id": plan["campaign_id"], "groups": len(coordinates), "runs": len(runs)}


def read_stage(stage):
    info = manifest.read_json(stage / "ready.json")
    if info["schema"] != "bfetch-stage-v1":
        raise ValueError("unknown stage schema")
    runtime = stage / "runtime"
    runtime_paths = {str(p.relative_to(stage)) for p in runtime.rglob("*") if not p.is_dir()}
    if runtime_paths != {name for name in info["files"] if name.startswith("runtime/")}:
        raise ValueError("runtime file inventory mismatch")
    if any(p.is_symlink() for p in runtime.rglob("*")):
        raise ValueError("unexpected link in transferred runtime")
    for path, expected in info["files"].items():
        if Path(path).is_absolute() or ".." in Path(path).parts:
            raise ValueError("unsafe stage inventory")
        if manifest.sha256_file(stage / path) != expected:
            raise ValueError(f"stage contents changed: {path}")
    plan = manifest.load_plan(stage / "plan.json")
    expected = {r["run_id"]: r for r in plan["runs"]}
    rows = []
    seen = set()
    checked_assets = set()
    for i, line in enumerate((stage / "jobs.txt").read_text().splitlines()):
        group, packet, binary, trace = line.split()
        if (group != f"g{i:06d}" or not re.fullmatch(r"[0-9a-f]{64}\.json", packet)
                or not all(re.fullmatch("[0-9a-f]{64}", d) for d in (binary, trace))):
            raise ValueError("malformed queue row")
        path = stage / "packets" / packet
        if manifest.sha256_file(path) != packet[:-5]:
            raise ValueError("packet digest mismatch")
        entry = manifest.read_json(path)
        if (entry["schema"] != "bfetch-group-v1" or entry["group"] != group or
                entry["submission_id"] != info["submission_id"] or entry["campaign_id"] != plan["campaign_id"]
                or not entry["runs"]):
            raise ValueError("packet header mismatch")
        for run in entry["runs"]:
            rid = run["run_id"]
            if (rid in seen or run != expected.get(rid) or binary != run["build"]["sha256"]
                    or trace != run["trace"]["sha256"]):
                raise ValueError("duplicated, substituted or misassigned run")
            seen.add(rid)
        for digest in (binary, trace):
            if digest not in checked_assets:
                if manifest.sha256_file(stage / "assets" / digest) != digest:
                    raise ValueError("staged asset digest mismatch")
                checked_assets.add(digest)
        rows.append((group, packet, binary, trace, entry["runs"]))
    if not rows or len(rows) != info["expected_groups"] or len(seen) != info["pending_runs"]:
        raise ValueError("empty or incomplete stage")
    return info, plan, rows


@runner.validation_pass()
def worker(packet, returned, timeout):
    # Condor transfers by basename. Both digest-bearing names and the plan's
    # independently recomputed run identities survive relocation to scratch.
    if not re.fullmatch(r"[0-9a-f]{64}\.json", packet) or manifest.sha256_file(packet) != packet[:-5]:
        raise ValueError("worker packet digest mismatch")
    entry = manifest.read_json(packet)
    if (entry["schema"] != "bfetch-group-v1" or not entry["runs"]
            or not re.fullmatch(r"returned-g[0-9]+-[0-9]+-[0-9]+", returned.name)
            or not returned.name.startswith("returned-" + entry["group"] + "-")):
        raise ValueError("invalid group launch")
    statuses = {}
    for run in entry["runs"]:
        manifest.validate_run(run)
        rid = run["run_id"]
        if rid in statuses:
            raise ValueError("duplicate run in packet")
        state, detail = runner.run_one(run, Path.cwd(), returned, timeout)
        statuses[rid] = state
        print(json.dumps({"run_id": rid, "state": state, "detail": detail}), flush=True)
    write_json(returned / "group.json", {"returned": returned.name, "packet": packet, "states": statuses})
    return all(state == "valid" for state in statuses.values())


def expanded(stage):
    import htcondor
    import classad

    info, _, rows = read_stage(stage)
    with working_directory(stage):
        submit = htcondor.Submit(Path("campaign.sub").read_text())
        if submit.getQArgs().strip() != "group,packet,binary,trace from jobs.txt":
            raise ValueError("unexpected queue statement")
        ads = list(submit.jobs(itemdata=submit.itemdata(), clusterid=1))
    if len(ads) != len(rows):
        raise ValueError("ClassAd expansion count mismatch")
    for i, (ad, (group, packet, binary, trace, _)) in enumerate(zip(ads, rows)):
        returned = f"returned-{group}-1-{i}"
        attrs = {"JobUniverse": 5, "RequestCpus": 1, "RequestMemory": info["memory_mib"],
                 "RequestDisk": 1024 * info["disk_mib"], "ShouldTransferFiles": "YES",
                 "WhenToTransferOutput": "ON_EXIT", "Cmd": str(stage / "launch.sh"),
                 "BfetchSubmissionId": info["submission_id"], "BfetchPacket": packet,
                 "Args": f"{packet} {returned} {info['timeout']}", "TransferOutput": returned,
                 "TransferInput": f"runtime,packets/{packet},assets/{binary},assets/{trace}",
                 "Out": f"logs/1.{i}.out", "Err": f"logs/1.{i}.err", "UserLog": str(stage / "logs/1.events")}
        for name, value in attrs.items():
            if ad[name] != value:
                raise ValueError(f"unexpected {name} in expanded ad: {ad[name]!r}")
        for arch, os_name, expected in (("X86_64", "LINUX", True), ("AARCH64", "LINUX", False),
                                        ("X86_64", "WINDOWS", False)):
            slot = classad.ClassAd(dict(Arch=arch, OpSys=os_name, Cpus=1, Memory=info["memory_mib"],
                                        Disk=1024 * info["disk_mib"], HasFileTransfer=True))
            if slot.matches(ad) != expected:
                raise ValueError(f"unexpected matchmaking result for {arch} {os_name}")
    return ads


def replay(stage):
    ads = expanded(stage)
    good = True
    for ad in ads:
        returned = ad["TransferOutput"]
        if (stage / returned).exists():
            raise ValueError("replay destination exists; use a fresh stage")
        with tempfile.TemporaryDirectory(prefix="bfetch-replay-") as tmp:
            execute = Path(tmp)
            cmd = Path(ad["Cmd"])
            shutil.copy2(cmd, execute / cmd.name)
            for item in ad["TransferInput"].split(","):
                src = stage / item
                dst = execute / src.name
                if src.is_dir():
                    shutil.copytree(src, dst)
                else:
                    shutil.copy2(src, dst)
            with (stage / ad["Out"]).open("xb") as out, (stage / ad["Err"]).open("xb") as err:
                rc = subprocess.run([str(execute / cmd.name), *shlex.split(ad["Args"])],
                                    cwd=execute, stdout=out, stderr=err).returncode
            witness = {"source": "offline-replay", "returned": returned, "exit_code": rc,
                       "submission_id": ad["BfetchSubmissionId"], "packet": ad["BfetchPacket"]}
            witness_path = stage / "logs" / f"{ad['ClusterId']}.{ad['ProcId']}.replay.json"
            with witness_path.open("xb") as stream:
                stream.write(manifest.canonical(witness))
            if (execute / returned).is_dir():
                shutil.copytree(execute / returned, stage / returned)
            print(json.dumps({"offline_replay": returned, "exit_code": rc}))
            good &= rc == 0
    return good


def evidence_json(path):
    """Read once so the imported digest covers the exact scheduler record checked."""
    def unique(pairs):
        result = dict(pairs)
        if len(result) != len(pairs):
            raise ValueError("duplicate job evidence key")
        return result

    if not path.is_file() or path.is_symlink():
        raise ValueError(f"missing regular scheduler evidence file {path}")
    raw = path.read_bytes()
    return json.loads(raw, object_pairs_hook=unique), hashlib.sha256(raw).hexdigest()


def terminal_exit(stage, submission_id, packet, bundle, cluster, proc, offline, history):
    """Corroborate wrapper termination independently of returned execute-side files."""
    replay = stage / "logs" / f"{cluster}.{proc}.replay.json"
    if offline:
        witness, digest = evidence_json(replay)
        code = witness.pop("exit_code")
        if witness != {"source": "offline-replay", "returned": bundle.name,
                       "submission_id": submission_id, "packet": packet}:
            raise ValueError("offline replay witness mismatch")
    else:
        if replay.exists():
            raise ValueError("offline replay files in live collection")
        if cluster not in history:
            rows, digest = evidence_json(stage / "logs" / f"{cluster}.history.json")
            if not isinstance(rows, list) or not rows:
                raise ValueError("expected nonempty condor_history JSON list")
            by_proc = {}
            for row in rows:
                pid = row["ProcId"]
                if (type(pid) is not int or pid in by_proc or type(row["ClusterId"]) is not int
                        or row["ClusterId"] != cluster or row["BfetchSubmissionId"] != submission_id):
                    raise ValueError("duplicate, unrelated or malformed scheduler history")
                by_proc[pid] = row
            history[cluster] = by_proc, digest
        by_proc, digest = history[cluster]
        ad = by_proc[proc]
        if (ad["BfetchPacket"] != packet or ad["JobStatus"] != 4
                or ad["ExitBySignal"] is not False):
            raise ValueError("live scheduler did not confirm normal terminal job for this packet")
        code = ad["ExitCode"]
    if type(code) is not int:
        raise ValueError("wrapper exit must be an integer")
    return code, digest


@runner.validation_pass()
def collect(plan_path, assets, stage, results, offline_replay=False):
    expected = manifest.load_plan(plan_path)
    info, plan, rows = read_stage(stage)
    if plan != expected:
        raise ValueError("stage belongs to a different campaign")
    packets = {group: (packet, runs) for group, packet, _, _, runs in rows}
    errors = []
    history = {}
    delivered = set()
    for bundle in sorted(stage.glob("returned-*")):
        parts = re.fullmatch(r"returned-(g[0-9]+)-([0-9]+)-([0-9]+)", bundle.name)
        if (not parts or parts[1] not in packets or int(parts[1][1:]) != int(parts[3])
                or not bundle.is_dir() or bundle.is_symlink()):
            errors.append(f"unexpected return: {bundle.name}")
            continue
        packet, runs = packets[parts[1]]
        ids = {r["run_id"] for r in runs}
        # No links are part of a legitimate runner result. Check before walking
        # any imported attempt files or interpreting group metadata.
        if any(p.is_symlink() or not (p.is_file() or p.is_dir()) for p in bundle.rglob("*")):
            errors.append(f"{bundle.name}: unexpected file type in returned data")
            continue
        found = {p.name for p in (bundle / "runs").glob("*")}
        if found - ids:
            errors.append(f"{bundle.name}: unexpected returned run identities")
            continue
        states = {r["run_id"]: runner.inspect_run(r, bundle, assets)[0] for r in runs}
        try:
            summary = manifest.read_json(bundle / "group.json")
        except (OSError, ValueError):
            summary = {}
        if summary != {"returned": bundle.name, "packet": packet, "states": states}:
            errors.append(f"{bundle.name}: missing or inconsistent worker summary")
            continue
        try:
            code, evidence_digest = terminal_exit(stage, info["submission_id"], packet, bundle,
                                                  int(parts[2]), int(parts[3]), offline_replay, history)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            errors.append(f"{bundle.name}: no verified terminal status: {exc}")
            continue
        expected_code = 0 if all(s == "valid" for s in states.values()) else 1
        if code != expected_code:
            errors.append(f"{bundle.name}: wrapper exit {code} inconsistent with member states")
            continue
        origin = {"mode": "offline-replay" if offline_replay else "scheduler-return",
                  "submission_id": info["submission_id"], "packet": packet, "group": parts[1],
                  "return": bundle.name, "terminal_evidence_sha256": evidence_digest}
        delivered.add(parts[1])
        for run in runs:
            rid = run["run_id"]
            state = states[rid]
            if state == "valid":
                state, _ = runner.import_one(run, bundle, results, assets, origin=origin)
            if state != "valid":
                errors.append(f"{bundle.name}/{rid}: {state}")
    errors.extend(f"{group}: missing valid group return" for group in sorted(packets.keys() - delivered))
    coverage = runner.coverage(plan, results, assets)
    print(json.dumps({"source": "offline-replay" if offline_replay else "scheduler-return",
                      "coverage": coverage, "return_errors": errors}, sort_keys=True))
    return coverage["complete"] and not errors


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="action", required=True)
    for name, args in (("prepare", ("plan", "assets", "stage")), ("expand", ("stage",)),
                       ("replay", ("stage",)), ("collect", ("plan", "assets", "stage", "results"))):
        parser = sub.add_parser(name)
        for arg in args:
            parser.add_argument(arg, type=Path)
        if name == "collect":
            parser.add_argument("--offline-replay", action="store_true",
                                help="require local replay witnesses instead of live scheduler history")
        if name == "prepare":
            parser.add_argument("--group-size", type=positive, default=1)
            for param in ("memory-mib", "disk-mib", "timeout"):
                parser.add_argument("--" + param, type=positive, required=True)
            parser.add_argument("--resume-from", type=Path)
    w = sub.add_parser("worker", help=argparse.SUPPRESS)
    w.add_argument("packet")
    w.add_argument("returned", type=Path)
    w.add_argument("timeout", type=positive)
    args = p.parse_args()
    if args.action == "worker":
        return worker(args.packet, args.returned, args.timeout)
    stage = args.stage.resolve()
    if args.action == "prepare":
        print(json.dumps(prepare(args.plan, args.assets, stage, args.group_size, args.memory_mib,
                                 args.disk_mib, args.timeout, args.resume_from)))
        return True
    if args.action == "expand":
        for ad in expanded(stage):
            print(ad)
        return True
    if args.action == "replay":
        return replay(stage)
    return collect(args.plan, args.assets, stage, args.results, args.offline_replay)


if __name__ == "__main__":
    try:
        sys.exit(0 if main() else 1)
    except (OSError, ValueError, KeyError, TypeError, RuntimeError) as exc:
        sys.exit(f"condor: {exc}")
