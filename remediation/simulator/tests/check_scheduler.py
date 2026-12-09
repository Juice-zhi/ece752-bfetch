"""Build isolated implementations and require the expected pass/failure signatures."""
from hashlib import sha256
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PIN = "0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb"
LIB = "cbp2025/lib/"
FILES = ["resource_schedule.h", "resource_schedule.cc"]
CXX = os.environ.get("CXX", "g++")
CASES = ["growth", "aliases", "arbitration", "limits", "differential"]


def run(args, **kw):
    return subprocess.run(args, text=True, check=True, **kw)


def snapshot():
    return {name: run(["git", "show", f"{PIN}:{LIB}{name}"], cwd=ROOT,
                      capture_output=True).stdout for name in FILES}


def substitute(files, name, before, after):
    if files[name].count(before) != 1:
        raise RuntimeError(f"mutation anchor changed in {name}")
    return {**files, name: files[name].replace(before, after)}


def evaluate(directory, label, files, cases, failing=(), audit=False, sanitized=False):
    source = directory / label
    source.mkdir()
    for name, contents in files.items():
        (source / name).write_text(contents)
    driver = ROOT / "audit/hardware/ring_check.cc" if audit else HERE / "scheduler.cc"
    shutil.copyfile(driver, source / "driver.cc")
    flags = ["-O2"]
    if sanitized:
        flags = ["-O1", "-g", "-fno-omit-frame-pointer", "-fsanitize=address,undefined",
                 "-fno-sanitize-recover=all", f"-fdebug-prefix-map={source}=."]
    command = [CXX, "-std=c++17", *flags, "-I.", "driver.cc", FILES[1], "-o", "check"]
    run(command, cwd=source)
    print(label, "binary_sha256", sha256((source / "check").read_bytes()).hexdigest())
    for case in cases:
        env = {**os.environ, "ASAN_OPTIONS": "detect_leaks=1", "UBSAN_OPTIONS": "halt_on_error=1"}
        result = subprocess.run(["./check", *([] if audit else [case])], cwd=source,
                                text=True, capture_output=True, env=env, timeout=60)
        message = (result.stdout + result.stderr).strip()
        print(f"{label} {case} exit={result.returncode}\n{message}")
        expected_code = 1 if case in failing else 0
        if result.returncode != expected_code:
            raise RuntimeError(f"{label}/{case} expected exit {expected_code}")
        if expected_code == 1 and not audit and f"{case} FAIL " not in message:
            raise RuntimeError(f"{label}/{case} failed without witness assertion")


def main():
    fixed = {name: (ROOT / LIB / name).read_text() for name in FILES}
    old = snapshot()
    print(run([CXX, "--version"], capture_output=True).stdout.splitlines()[0])
    print("original", PIN)
    for name in FILES:
        print(name, "corrected_sha256", sha256(fixed[name].encode()).hexdigest())
    with tempfile.TemporaryDirectory() as tmp:
        directory = Path(tmp)
        evaluate(directory, "fixed", fixed, CASES)
        evaluate(directory, "fixed-asan-ubsan", fixed, CASES, sanitized=True)
        evaluate(directory, "audit-oracle-fixed", fixed, ["seed752"], audit=True)
        evaluate(directory, "audit-oracle-old", old, ["seed752"], ["seed752"], audit=True)
        evaluate(directory, "old", old, ["growth", "aliases", "arbitration"],
                 ["growth", "aliases"])
        # Remove the mask bug from the historical code. The power-of-two growth
        # failure must remain, and the empty-at-expansion alias control must pass.
        modulo = substitute(old, FILES[0], "((x) & ((y)-1))", "((x) % (y))")
        evaluate(directory, "old-modulo-only", modulo, ["growth", "aliases"], ["growth"])
        # Independently repair just the old-copy loop. The directed alias case
        # starts with no live claims, so that failure is independent of copying.
        original_copy = """   sched = new uint64_t[depth];
   for (i = 0; i < old_depth; i++)
      sched[i] = old[i];
   for (i = old_depth; i < depth; i++)
      sched[i] = 0;"""
        remapped_copy = """   sched = new uint64_t[depth]();
   for (i = base_cycle; i < base_cycle + old_depth; ++i)
      sched[i % depth] = old[i % old_depth];"""
        remap = substitute(old, FILES[1], original_copy, remapped_copy)
        evaluate(directory, "old-remap-only", remap, ["growth", "aliases"], ["aliases"])
        query = substitute(fixed, FILES[1], "return available_cycle(try_cycle, MAX_CYCLE);",
                           "return const_cast<resource_schedule *>(this)->schedule(try_cycle);")
        evaluate(directory, "consuming-query", query, ["arbitration"], ["arbitration"])
        expiry = substitute(fixed, FILES[1], "reservations.lower_bound(new_base_cycle)",
                            "reservations.upper_bound(new_base_cycle)")
        evaluate(directory, "inclusive-expiry", expiry, ["aliases", "arbitration"],
                 ["aliases", "arbitration"])
    print("all expected controls and mutations detected")


if __name__ == "__main__":
    main()
