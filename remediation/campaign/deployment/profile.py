#!/usr/bin/env python3
"""Profile a fresh Linux campaign trial and verify its coverage independently."""
import argparse
import datetime
import hashlib
import json
import math
import os
import platform
import resource
import signal
import stat
import subprocess
import sys
import time
from pathlib import Path


RUNNER = Path(__file__).resolve().parents[1] / "runner.py"


def read(path):
    try:
        return path.read_text().strip()
    except (FileNotFoundError, ProcessLookupError):
        return None


def sha256(path):
    with path.open("rb") as stream:
        digest = hashlib.sha256()
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)
        return digest.hexdigest()


def topology():
    cpus = sorted(os.sched_getaffinity(0))
    cores = set()
    for cpu in cpus:
        root = Path(f"/sys/devices/system/cpu/cpu{cpu}/topology")
        package, core = read(root / "physical_package_id"), read(root / "core_id")
        if package is None or core is None:
            cores = None
            break
        cores.add((package, core))
    # Retain ancestor limits too. A leaf with cpu.max = max can inherit a cap.
    base = Path("/sys/fs/cgroup")
    limits = []
    for line in Path("/proc/self/cgroup").read_text().splitlines():
        if line.startswith("0::"):
            relative = Path(line[3:].lstrip("/"))
            if ".." in relative.parts:
                break
            current = base / relative
            while current.is_relative_to(base):
                if (current / "cgroup.controllers").exists():
                    limits.append({k: read(current / k) for k in
                                   ("cpu.max", "memory.max", "memory.current")})
                current = current.parent
    return {"kernel": platform.release(), "arch": platform.machine(),
            "hostname": platform.node(), "python": platform.python_version(),
            "affinity_cpus": cpus, "affinity_physical_cores": len(cores) if cores is not None else None,
            "cgroup_v2_leaf_then_ancestor_limits": limits}


def available_kib():
    fields = Path("/proc/meminfo").read_text().splitlines()
    return next(int(line.split()[1]) for line in fields if line.startswith("MemAvailable:"))


def tree_rss_kib(pid):
    """Read current RSS for each observed process descended from a multi-threaded driver."""
    # /proc/PID/task/TID/children requires CONFIG_PROC_CHILDREN and is absent
    # on some CAE/cloud kernels. Snapshot Linux PPIDs, including thread children.
    children = {}
    rss = {}
    for process in Path("/proc").iterdir():
        if not process.name.isdecimal():
            continue
        try:
            fields = (process / "stat").read_bytes().rsplit(b") ", 1)[1].split()
        except (FileNotFoundError, ProcessLookupError, PermissionError):
            continue
        process_id = int(process.name)
        # Linux proc_pid_stat(5): after comm (field 2), PPID is field 4 and
        # resident pages is field 24. comm itself may contain ')' or spaces.
        children.setdefault(int(fields[1]), []).append(process_id)
        rss[process_id] = int(fields[21])
    pending, seen = [pid], set()
    while pending:
        child = pending.pop()
        if child not in seen:
            seen.add(child)
            pending.extend(children.get(child, []))
    return sum(rss.get(child, 0) for child in seen) * os.sysconf("SC_PAGE_SIZE") // 1024


def scratch_bytes(path):
    """Sample logical lengths of regular files. Deduplicate simultaneous hard links."""
    seen = set()
    size = 0
    for directory, _, files in os.walk(path):
        for name in files:
            try:
                entry = (Path(directory) / name).lstat()
            except FileNotFoundError:
                continue  # Worker atomically renamed/removed an attempt.
            identity = (entry.st_dev, entry.st_ino)
            if stat.S_ISREG(entry.st_mode) and identity not in seen:
                seen.add(identity)
                size += entry.st_size
    return size


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("matrix", type=Path)
    cli.add_argument("assets", type=Path)
    cli.add_argument("trial", type=Path, help="new directory (refuses reuse)")
    cli.add_argument("--workers", type=int, required=True)
    cli.add_argument("--timeout", type=float, required=True, help="per simulation, seconds")
    cli.add_argument("--sample-seconds", type=float, default=2)
    args = cli.parse_args()
    if args.workers < 1 or not all(math.isfinite(x) and x > 0 for x in (args.timeout, args.sample_seconds)):
        cli.error("worker count, timeout and sample interval must be positive and finite")
    trial = args.trial.resolve()
    trial.mkdir(parents=True, exist_ok=False)
    matrix = args.matrix.resolve()
    store = trial / "results"
    common = [str(matrix), str(store), "--assets", str(args.assets.resolve())]
    # Run Python by its resolved deployment environment, preserving venv activation.
    run = [sys.executable, str(RUNNER), "run", *common, "--workers", str(args.workers),
           "--timeout", str(args.timeout)]
    verify = [sys.executable, str(RUNNER), "status", *common]
    record = {"schema": "bfetch-linux-trial/v1", "host": topology(),
              "start_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
              "matrix_sha256": sha256(matrix), "runner_sha256": sha256(RUNNER),
              "profile_sha256": sha256(Path(__file__)), "run_argv": run, "status_argv": verify,
              "sample_seconds": args.sample_seconds}
    sandbox = trial / "scratch"
    sandbox.mkdir()
    # Confine live staging to the measured filesystem. This is a single-host trial.
    worker_env = dict(os.environ, TMPDIR=str(sandbox))
    worker_env.pop("_CONDOR_SCRATCH_DIR", None)
    record["tmpdir"] = str(sandbox)
    min_available = available_kib()
    max_tree_rss = 0
    max_bytes = 0
    samples = 0
    with (trial / "runner.stdout").open("wb") as out, (trial / "runner.stderr").open("wb") as err:
        start = time.monotonic()
        proc = subprocess.Popen(run, stdout=out, stderr=err, env=worker_env)
        try:
            while proc.poll() is None:
                max_bytes = max(max_bytes, scratch_bytes(store) + scratch_bytes(sandbox))
                max_tree_rss = max(max_tree_rss, tree_rss_kib(proc.pid))
                min_available = min(min_available, available_kib())
                samples += 1
                try:
                    proc.wait(timeout=args.sample_seconds)
                except subprocess.TimeoutExpired:
                    continue
        except BaseException:
            proc.send_signal(signal.SIGTERM)
            proc.wait()
            raise
        elapsed = time.monotonic() - start
    # This fresh profiler process has launched only the runner so far.
    usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    max_bytes = max(max_bytes, scratch_bytes(store) + scratch_bytes(sandbox))
    with (trial / "status.stdout").open("wb") as out, (trial / "status.stderr").open("wb") as err:
        status = subprocess.run(verify, stdout=out, stderr=err)
    try:
        coverage = json.loads((trial / "status.stdout").read_text())
        states = coverage["states"]
        verified = (coverage["complete"] is True and isinstance(states, dict)
                    and bool(states) and set(states.values()) == {"valid"})
    except (AttributeError, KeyError, TypeError, ValueError):
        states, verified = {}, False
    stable = sha256(matrix) == record["matrix_sha256"]
    accepted = stable and proc.returncode == 0 and status.returncode == 0 and verified
    record.update({"run_exit": proc.returncode, "status_exit": status.returncode,
                   "accepted_trial": accepted, "matrix_unchanged": stable, "wall_s": elapsed,
                   "validated_jobs_per_hour": 3600 * len(states) / elapsed if accepted else None,
                   "user_cpu_s": usage.ru_utime, "system_cpu_s": usage.ru_stime,
                   "largest_process_rss_kib": usage.ru_maxrss, "major_faults": usage.ru_majflt,
                   "block_inputs": usage.ru_inblock, "block_outputs": usage.ru_oublock,
                   "min_sampled_host_mem_available_kib": min_available, "periodic_samples": samples,
                   "max_sampled_tree_rss_kib": max_tree_rss,
                   "max_observed_results_plus_scratch_file_bytes": max_bytes,
                   "status_stdout_sha256": sha256(trial / "status.stdout")})
    pending = trial / "profile.partial"
    pending.write_text(json.dumps(record, sort_keys=True, indent=2) + "\n")
    pending.replace(trial / "profile.json")
    print(trial / "profile.json")
    return 0 if accepted else 1


if __name__ == "__main__":
    def interrupted(signum, frame):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, interrupted)
    sys.exit(main())
