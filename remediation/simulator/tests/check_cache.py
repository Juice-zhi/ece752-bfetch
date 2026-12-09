#!/usr/bin/env python3
"""Rebuild both cache witnesses, run ASan/UBSan/LeakSanitizer, and kill semantic mutants."""
import argparse
import hashlib
import os
from pathlib import Path
import resource
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[3]
BASE = "0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb"
LIB = ROOT / "cbp2025/lib"
CASE = ROOT / "remediation/simulator/tests/cache_events.cc"


def run(args, **kwargs):
    return subprocess.run(args, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          text=True, **kwargs)


def compile_binary(cache, case, out, compiler, flags):
    args = [compiler, "-std=c++17", *flags, "-I", str(cache), "-I", str(LIB), str(case),
            str(cache / "cache.cc"), str(cache / "parameters.cc"), "-o", str(out)]
    result = run(args)
    if result.returncode:
        raise RuntimeError(f"{args}\n{result.stdout}")


def execute(binary, **kwargs):
    r = run([binary], **kwargs)
    if r.returncode:
        raise RuntimeError(f"{binary}: {r.returncode}\n{r.stdout}")
    return r.stdout


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cxx", default=os.environ.get("CXX", "g++"))
    parser.add_argument("--trace", type=Path, help="save passive internal event stream of three directed cases")
    parser.add_argument("--quick", action="store_true", help="skip semantic mutants and sanitizers")
    args = parser.parse_args()
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    print(run([args.cxx, "--version"], check=True).stdout.splitlines()[0], flush=True)

    with tempfile.TemporaryDirectory(prefix="cache-timeline-") as temp:
        d = Path(temp)
        for file in ("cache.h", "cache.cc", "parameters.h", "parameters.cc"):
            blob = run(["git", "show", f"{BASE}:cbp2025/lib/{file}"], check=True)
            (d / file).write_text(blob.stdout)
        compile_binary(d, ROOT / "audit/cache/cache_cases.cc", d / "before", args.cxx, ["-O2"])
        original = execute(d / "before")
        assert original == (ROOT / "audit/cache/cache_cases.out").read_text()
        print(f"BASE {BASE}\n{original}", end="", flush=True)
        compile_binary(LIB, CASE, d / "corrected", args.cxx, ["-O2", "-Wall", "-Wextra", "-Werror"])
        clean = execute(d / "corrected")
        assert execute(d / "corrected") == clean
        print("corrected standalone executable SHA256", hashlib.sha256((d / "corrected").read_bytes()).hexdigest())
        print(clean, end="", flush=True)
        # Same binary and inputs; stderr tracing may never influence tag or confidence decisions.
        unlogged = run([d / "corrected", "--timelines"], check=True)
        logged = subprocess.run([d / "corrected", "--timelines"], cwd=ROOT, capture_output=True,
                                text=True, check=True, env=dict(os.environ, SIM_CACHE_LOG="1"))
        assert logged.stdout == unlogged.stdout and "C MERGE " in logged.stderr and "C TOUCH " in logged.stderr
        if args.trace:
            args.trace.write_text(logged.stderr)
        print("PASS logged/unlogged directed timelines: byte-identical stdout", flush=True)
        if args.quick:
            return
        compile_binary(LIB, CASE, d / "san", args.cxx, ["-O1", "-g", "-fno-omit-frame-pointer",
                                                      "-fno-sanitize-recover=all", "-fsanitize=address,undefined",
                                                      "-no-pie"])
        assert execute(d / "san", env=dict(os.environ, ASAN_OPTIONS="detect_leaks=1")) == clean
        print("PASS ASan UBSan LeakSanitizer", flush=True)
        # Only compile succeeds and an ordinary witness assertion fires count as a kill.
        replacements = {
            "host-order events": ("return key > other.key;",
                                  "return std::get<3>(key) > std::get<3>(other.key);"),
            "pending BFetch ownership theft": ("miss.merged_demand |= !pf;",
                                               "if (pf) miss.owner.first = req; miss.merged_demand |= !pf;"),
            "LRU before invalid": ("if (!lines[way].valid) { victim = way; break; }", ""),
            "ignore LRU insertion": ("insert_lru ? assoc - 1 : 0", "insert_lru ? 0 : 0"),
            "install future tag": ("if (lines[i].valid && lines[i].block == block) return true;",
                                   "if (pending.count(block) || (lines[i].valid && lines[i].block == block)) return true;"),
            "shallow lookup before lower hit": ("events->add(decision, level, priority,",
                                                "events->add(decision, 100 - level, priority,"),
            "train SQ as cache-data": ("if (req.kind == CacheAccess::Load && !owner.data_claimed)",
                                      "if (req.kind != CacheAccess::Store && !owner.data_claimed)"),
            "discard probe provenance": ("record_feedback(owner, true, cycle, req.kind);",
                                         "if (!owner.first.probe) record_feedback(owner, true, cycle, req.kind);"),
        }
        sources = (LIB / "cache.cc").read_text()
        (d / "cache.h").write_text((LIB / "cache.h").read_text())
        for name, (original, changed) in replacements.items():
            assert sources.count(original) == 1, name
            (d / "cache.cc").write_text(sources.replace(original, changed))
            compile_binary(d, CASE, d / "mutation", args.cxx, ["-O1"])
            result = run([d / "mutation"])
            if result.returncode == 0 or "Assertion" not in result.stdout:
                raise AssertionError((name, result.returncode, result.stdout))
            print("KILLED", name, result.stdout.splitlines()[-1], flush=True)


if __name__ == "__main__":
    main()
