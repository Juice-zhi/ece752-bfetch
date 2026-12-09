"""Linux local and transfer-worker execution for pinned B-Fetch manifests."""
import argparse
import contextlib
from contextvars import ContextVar
import fcntl
import hashlib
import json
import math
import os
import platform
from pathlib import Path
import re
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

from manifest import canonical, load_plan, sha256_file, validate_plan, validate_run
from report import MAX_REPORT_BYTES, parse_report

# A fresh single-threaded Linux child installs its parent-death signal before
# execve. preexec_fn in a multithreaded parent could deadlock before exec.
EXEC_CHILD = """
import ctypes, os, signal, sys
if ctypes.CDLL(None, use_errno=True).prctl(1, signal.SIGKILL, 0, 0, 0) != 0:
    raise SystemExit(125)
if os.getppid() != int(sys.argv[1]):
    raise SystemExit(125)
os.execve(sys.argv[2], sys.argv[2:], os.environ)
"""
EXEC_ENV = {"LC_ALL": "C", "TZ": "UTC", "PATH": "/usr/bin:/bin"}
ATTEMPT_ID = re.compile(r"[a-f0-9]{32}\Z")
HOST_FIELDS = {"node", "machine", "kernel", "supervisor_python", "system_python_path", "system_python_sha256"}


def _host():
    system_python = Path("/usr/bin/python3")
    return {"node": platform.node(), "machine": platform.machine(), "kernel": platform.release(),
            "supervisor_python": sys.version, "system_python_path": str(system_python.resolve()),
            "system_python_sha256": sha256_file(system_python) if system_python.exists() else ""}


def _sync_dir(directory):
    fd = os.open(directory, os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _publish(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".writing-", delete=False) as stream:
        tmp = Path(stream.name)
        try:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise
    try:
        os.replace(tmp, path)
        _sync_dir(path.parent)
    finally:
        tmp.unlink(missing_ok=True)


def _dir(path):
    if not stat.S_ISDIR(path.lstat().st_mode):
        raise ValueError(f"expected real directory: {path}")
    return path


def _file(path):
    if not stat.S_ISREG(path.lstat().st_mode):
        raise ValueError(f"expected regular file: {path}")
    return path


def _bounded(path, limit):
    with _file(path).open("rb") as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError(f"size limit exceeded: {path}")
    return data


def _metadata(path):
    raw = _bounded(path, 1024 * 1024)
    try:
        value = json.loads(raw)
    except RecursionError as exc:
        raise ValueError("excessively nested metadata") from exc
    if not isinstance(value, dict) or canonical(value) != raw:
        raise ValueError(f"noncanonical metadata: {path}")
    return value


def _digest(data):
    return hashlib.sha256(data).hexdigest()


_verified_assets = ContextVar("verified_assets", default=None)


@contextlib.contextmanager
def validation_pass():
    """Share asset checks inside one read pass. New passes reread file contents."""
    if _verified_assets.get() is not None:
        yield
        return
    checked = {}
    token = _verified_assets.set(checked)
    try:
        yield
        for path, stamp in checked.items():
            if _stamp(path) != stamp:
                raise ValueError(f"asset changed during validation: {path}")
    finally:
        _verified_assets.reset(token)


def _stamp(path):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode):
        raise ValueError(f"expected regular asset: {path}")
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def _asset(directory, spec):
    path = _dir(Path(directory)).absolute() / spec["sha256"]
    checked = _verified_assets.get()
    before = _stamp(path)
    if before[2] != spec["bytes"]:
        raise ValueError(f"asset size mismatch: {path}")
    if checked is not None and path in checked:
        if checked[path] != before:
            raise ValueError(f"asset changed during validation: {path}")
    else:
        if sha256_file(path) != spec["sha256"] or _stamp(path) != before:
            raise ValueError(f"asset digest mismatch: {path}")
        if checked is not None:
            checked[path] = before
    return path


def _check_assets(run, assets):
    for key in ("trace", "build"):
        _asset(assets, run[key])


def _root(results, run):
    return Path(results) / "runs" / run["run_id"]


def _mkdir(path):
    path.mkdir(exist_ok=True)
    _dir(path)


@contextlib.contextmanager
def _lock(run, results):
    results = Path(results)
    results.mkdir(parents=True, exist_ok=True)
    _dir(results)
    base = _root(results, run)
    for path in (base.parent, base, base / "attempts"):
        _mkdir(path)
        _sync_dir(path.parent)
    fd = os.open(base / "lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError("unexpected lock file type")
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield base
    finally:
        os.close(fd)


class _RunState(ValueError):
    def __init__(self, state, message):
        super().__init__(message)
        self.state = state


def _read_result(run, results, assets):
    base = _root(results, run)
    for path in (base.parent.parent, base.parent, base):
        try:
            _dir(path)
        except FileNotFoundError as exc:
            raise _RunState("missing", "no run directory") from exc
    if os.path.lexists(base / "conflict.json"):
        raise ValueError("independent valid outputs conflicted; inspect conflict.json")
    pointer = base / "current.json"
    if not os.path.lexists(pointer):
        raise _RunState("incomplete", "no published attempt")
    current = _metadata(pointer)
    if (set(current) != {"schema", "attempt_id", "run_id", "receipt_sha256"}
            or current["schema"] != "bfetch-current-v1" or current["run_id"] != run["run_id"]
            or not isinstance(current["attempt_id"], str) or not ATTEMPT_ID.fullmatch(current["attempt_id"])):
        raise ValueError("invalid current attempt identity")
    attempt = _dir(_dir(base / "attempts") / current["attempt_id"])
    if _bounded(attempt / "run.json", 1024 * 1024) != canonical(run):
        raise ValueError("stored manifest differs from required run")
    if current["receipt_sha256"] is None:
        raise _RunState("incomplete", "attempt started without published receipt")
    receipt = _metadata(attempt / "receipt.json")
    if _digest(canonical(receipt)) != current["receipt_sha256"]:
        raise ValueError("receipt digest mismatch")
    if (set(receipt) != {"schema", "attempt_id", "run_id", "argv", "env", "exit_code",
                         "build_sha256", "trace_sha256", "stdout_sha256", "stderr_sha256", "state", "detail", "host", "import"}
            or receipt["schema"] != "bfetch-receipt-v1" or receipt["run_id"] != run["run_id"]
            or receipt["attempt_id"] != attempt.name or receipt["argv"] != run["argv"]
            or receipt["env"] != EXEC_ENV or not isinstance(receipt["detail"], str)
            or type(receipt["host"]) is not dict or set(receipt["host"]) != HOST_FIELDS
            or not all(type(v) is str for v in receipt["host"].values())):
        raise ValueError("invalid execution receipt")
    if receipt["import"] is not None:
        info = receipt["import"]
        if not isinstance(info, dict) or set(info) != {"origin", "receipt_sha256"}:
            raise ValueError("invalid import evidence")
        _check_origin(info["origin"])
        original = _metadata(attempt / "imported-receipt.json")
        if (not isinstance(original.get("attempt_id"), str) or not ATTEMPT_ID.fullmatch(original["attempt_id"])
                or original.get("import") is not None or _digest(canonical(original)) != info["receipt_sha256"]
                or canonical(dict(original, attempt_id=attempt.name, **{"import": info})) != canonical(receipt)):
            raise ValueError("source execution receipt mismatch")
    raw = _bounded(attempt / "stdout", MAX_REPORT_BYTES)
    if (_digest(raw) != receipt["stdout_sha256"]
            or sha256_file(_file(attempt / "stderr")) != receipt["stderr_sha256"]):
        raise ValueError("raw stream digest mismatch")
    if receipt["state"] in ("failed", "invalid"):
        raise _RunState(receipt["state"], receipt["detail"])
    if (receipt["state"] != "valid" or type(receipt["exit_code"]) is not int or receipt["exit_code"] != 0
            or receipt["build_sha256"] != run["build"]["sha256"]
            or receipt["trace_sha256"] != run["trace"]["sha256"]):
        raise ValueError("unsuccessful exit or inconsistent staged input digests")
    _check_assets(run, assets)
    metrics = parse_report(raw, run)
    if _metadata(pointer) != current or os.path.lexists(base / "conflict.json"):
        raise ValueError("attempt changed during validation")
    return receipt, metrics


def accepted(run, results, assets):
    """Read the current immutable attempt and independently verify its evidence."""
    validate_run(run)
    try:
        return _read_result(run, results, assets)
    except (OSError, KeyError, TypeError) as exc:
        raise ValueError(str(exc)) from exc


def _inspect(run, results, assets, evidence):
    try:
        receipt, metrics = accepted(run, results, assets)
        if evidence is not None:
            evidence[run["run_id"]] = receipt, metrics
        return "valid", receipt["attempt_id"]
    except _RunState as exc:
        return exc.state, str(exc)
    except ValueError as exc:
        return "invalid", str(exc)


def inspect_run(run, results, assets):
    return _inspect(run, results, assets, None)


@validation_pass()
def coverage(plan, results, assets, *, evidence=None):
    """Require exactly the expected set, independent of scheduling/worker status."""
    validate_plan(plan)
    states, details = {}, {}
    for run in plan["runs"]:
        key = run["run_id"]
        states[key], details[key] = _inspect(run, results, assets, evidence)
    store = Path(results)
    unexpected = []
    if store.exists():
        unexpected.extend(str(p.name) for p in _dir(store).iterdir() if p.name != "runs")
    runs = store / "runs"
    if runs.exists():
        unexpected.extend("runs/" + p.name for p in _dir(runs).iterdir() if p.name not in states)
    return {"campaign_id": plan["campaign_id"], "states": states, "details": details,
            "unexpected": sorted(unexpected),
            "complete": bool(states) and not unexpected and all(s == "valid" for s in states.values())}


def _kill_group(proc):
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


def _simulate(run, work, out, err, timeout, stop):
    if stop is not None and stop.is_set():
        return None, "interrupted"
    command = [sys.executable, "-I", "-c", EXEC_CHILD, str(os.getpid()), *run["argv"]]
    with subprocess.Popen(command, cwd=work, env=EXEC_ENV, stdin=subprocess.DEVNULL,
                          stdout=out, stderr=err, start_new_session=True) as proc:
        deadline = time.monotonic() + timeout
        try:
            while True:
                if stop is not None and stop.is_set():
                    _kill_group(proc)
                    return proc.wait(), "interrupted"
                left = deadline - time.monotonic()
                if left <= 0:
                    _kill_group(proc)
                    return proc.wait(), "timeout"
                try:
                    return proc.wait(timeout=min(left, 0.15)), ""
                except subprocess.TimeoutExpired:
                    continue
        finally:
            if proc.returncode is None:
                _kill_group(proc)
                proc.wait()


def _verify_copy(spec, path):
    if path.stat().st_size != spec["bytes"] or sha256_file(path) != spec["sha256"]:
        raise ValueError(f"staged digest mismatch: {path.name}")


def _perform(run, assets, attempt, timeout, stop):
    status, detail, code = "invalid", "", None
    build_hash = trace_hash = None
    with (attempt / "stdout").open("xb") as out, (attempt / "stderr").open("xb") as err:
        try:
            # Scratch remains private; successful and handled failed attempts retain only raw streams.
            scratch = os.environ.get("_CONDOR_SCRATCH_DIR") or None
            with tempfile.TemporaryDirectory(prefix=f"bfetch-{attempt.name}-", dir=scratch) as raw:
                work = Path(raw)
                shutil.copyfile(attempt / "run.json", work / "run.json")
                for key, name in (("build", "simulator"), ("trace", "trace.gz")):
                    spec = run[key]
                    target = work / name
                    source = _file(_dir(Path(assets)) / spec["sha256"])
                    shutil.copyfile(source, target)
                    _verify_copy(spec, target)
                    target.chmod(0o500 if key == "build" else 0o400)
                build_hash, trace_hash = run["build"]["sha256"], run["trace"]["sha256"]
                code, detail = _simulate(run, work, out, err, timeout, stop)
                if detail or code != 0:
                    status, detail = "failed", detail or f"exit {code}"
                else:
                    # Detect mutations during execution in addition to receipt-time validation.
                    _verify_copy(run["build"], work / "simulator")
                    _verify_copy(run["trace"], work / "trace.gz")
                    if (work / "run.json").read_bytes() != canonical(run):
                        raise ValueError("staged manifest changed")
                    parse_report(_bounded(attempt / "stdout", MAX_REPORT_BYTES), run)
                    status = "valid"
        except (ValueError, OSError) as exc:
            detail = str(exc)
        for stream in (out, err):
            stream.flush()
            os.fsync(stream.fileno())
    return {"schema": "bfetch-receipt-v1", "attempt_id": attempt.name, "run_id": run["run_id"],
            "argv": run["argv"], "env": EXEC_ENV, "host": _host(), "import": None, "state": status, "detail": detail, "exit_code": code,
            "build_sha256": build_hash, "trace_sha256": trace_hash,
            "stdout_sha256": sha256_file(attempt / "stdout"), "stderr_sha256": sha256_file(attempt / "stderr")}


def _current(run, attempt_id, digest):
    return canonical({"schema": "bfetch-current-v1", "attempt_id": attempt_id, "run_id": run["run_id"],
                      "receipt_sha256": digest})


def run_one(run, assets, results, timeout, stop=None):
    validate_run(run)
    if isinstance(timeout, bool) or not math.isfinite(timeout) or timeout <= 0:
        raise ValueError("timeout must be finite and positive")
    try:
        with _lock(run, results) as base:
            state, detail = inspect_run(run, results, assets)
            if state == "valid" or os.path.lexists(base / "conflict.json"):
                return state, detail
            if stop is not None and stop.is_set():
                return "incomplete", "interrupted before start"
            attempt = base / "attempts" / uuid.uuid4().hex
            attempt.mkdir()
            _sync_dir(attempt.parent)
            _publish(attempt / "run.json", canonical(run))
            _publish(base / "current.json", _current(run, attempt.name, None))
            receipt = _perform(run, assets, attempt, timeout, stop)
            payload = canonical(receipt)
            _publish(attempt / "receipt.json", payload)
            _publish(base / "current.json", _current(run, attempt.name, _digest(payload)))
            return inspect_run(run, results, assets)
    except BlockingIOError:
        return "incomplete", "another worker holds the run lock"
    except (ValueError, OSError) as exc:
        return "invalid", str(exc)


def _check_origin(origin):
    if (type(origin) is not dict or not origin.get("mode")
            or not all(type(k) is str and type(v) is str for k, v in origin.items())):
        raise ValueError("invalid import origin")


def import_one(run, incoming_results, results, assets, *, origin=None):
    """Verify transfer into a new private attempt before atomic destination publication."""
    try:
        receipt, _ = accepted(run, incoming_results, assets)
        if receipt["import"] is not None:
            raise ValueError("expected direct worker return; received a previously imported copy")
        origin = {"mode": "direct-import"} if origin is None else origin
        _check_origin(origin)
        with _lock(run, results) as base:
            if os.path.lexists(base / "conflict.json"):
                return "invalid", "previous output conflict"
            existing = None
            if inspect_run(run, results, assets)[0] == "valid":
                existing, _ = accepted(run, results, assets)
            if existing is not None:
                fields = ("stdout_sha256", "stderr_sha256")
                if all(existing[k] == receipt[k] for k in fields):
                    return "valid", existing["attempt_id"]
                _publish(base / "conflict.json", canonical({"existing": existing, "incoming": receipt}))
                return "invalid", "conflicting valid outputs"
            src = _root(incoming_results, run) / "attempts" / receipt["attempt_id"]
            dst = base / "attempts" / uuid.uuid4().hex
            dst.mkdir()
            _sync_dir(dst.parent)
            _publish(dst / "run.json", canonical(run))
            for name in ("stdout", "stderr"):
                with _file(src / name).open("rb") as data, (dst / name).open("xb") as copy:
                    shutil.copyfileobj(data, copy)
                    copy.flush()
                    os.fsync(copy.fileno())
                if sha256_file(dst / name) != receipt[name + "_sha256"]:
                    raise ValueError("transferred stream differs from validated digest")
            _publish(dst / "imported-receipt.json", canonical(receipt))
            receipt = {**receipt, "attempt_id": dst.name,
                       "import": {"origin": origin, "receipt_sha256": _digest(canonical(receipt))}}
            payload = canonical(receipt)
            _publish(dst / "receipt.json", payload)
            _publish(base / "current.json", _current(run, dst.name, _digest(payload)))
            return inspect_run(run, results, assets)
    except BlockingIOError:
        return "incomplete", "another worker holds the destination lock"
    except (OSError, ValueError) as exc:
        return "invalid", str(exc)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    local = actions.add_parser("run")
    local.add_argument("--workers", type=int, required=True)
    local.add_argument("--timeout", type=float, required=True, help="seconds per simulator process")
    for sub in (local, actions.add_parser("status")):
        sub.add_argument("matrix", type=Path)
        sub.add_argument("results", type=Path)
        sub.add_argument("--assets", type=Path, required=True)
    args = parser.parse_args(argv)
    plan = load_plan(args.matrix)
    stop = threading.Event()
    driver_failed = False
    if args.action == "run":
        if args.workers < 1 or args.timeout <= 0 or not math.isfinite(args.timeout):
            parser.error("workers and finite timeout must be positive")
        for sig in (signal.SIGINT, signal.SIGTERM):
            signal.signal(sig, lambda *_: stop.set())
        def execute(run):
            if stop.is_set():
                return "incomplete", "interrupted before dispatch"
            return run_one(run, args.assets, args.results, args.timeout, stop)
        with ThreadPoolExecutor(max_workers=min(args.workers, len(plan["runs"]))) as workers:
            for state, _ in workers.map(execute, plan["runs"]):
                if state != "valid":
                    driver_failed = True
    summary = coverage(plan, args.results, args.assets)
    print(json.dumps(summary, sort_keys=True))
    return int(driver_failed or stop.is_set() or not summary["complete"])


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, KeyError, OSError) as error:
        print(f"campaign runner: {error}", file=sys.stderr)
        sys.exit(2)
