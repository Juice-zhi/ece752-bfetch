"""Run origin tracking, allocator perturbations or an instrumented executable on pinned inputs."""
import argparse
import gzip
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from trace_pairs import ROOT, GEOMETRY, START, build, counter, digest, git, safe_extract


def collect(revision, method, output):
    revision = git("rev-parse", revision + "^{commit}").decode().strip()
    expected_defect = revision == START
    src_id = git("rev-parse", revision + ":cbp2025").decode().strip()
    opt = "-O1 -g1 -fsanitize=address,undefined -fno-omit-frame-pointer"
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        src = safe_extract(revision, work)
        binary, build_info = build(src, [f"OPT={opt}"] if method == "asan" else ())
        rows = []
        if method == "asan":
            trace = src / "sample_traces/int/sample_int_trace.gz"
            variants = [("oracle", ["-b", "-N", "-B", "oracle", "-K", GEOMETRY + ",probe=64"]),
                        ("real", ["-P", "-B", "core", "-W", "20", "-K", GEOMETRY + ",probe=64"])]
            instructions = 997301
        else:
            trace = work / "fp10k.gz"
            subprocess.run([sys.executable, ROOT / "audit/predictors/trace_prefix.py",
                            src / "sample_traces/fp/sample_fp_trace.gz", "10000", trace], check=True)
            variants = [("off", ["-b", "-N"]), ("core", ["-b", "-N", "-B", "core", "-K", GEOMETRY + ",probe=64"])]
            instructions = 10000

        for label, flags in variants:
            for fill in ((0, 85, 170) if method == "perturb" else (None,)):
                env, prefix = {}, []
                if method == "asan":
                    env = dict(ASAN_OPTIONS="detect_leaks=1:halt_on_error=1",
                               UBSAN_OPTIONS="halt_on_error=1:print_stacktrace=1")
                elif method == "perturb":
                    env = dict(MALLOC_PERTURB_=str(fill))
                elif method == "memcheck":
                    prefix = [os.environ.get("VALGRIND", "valgrind"), "--tool=memcheck",
                              "--track-origins=yes", "--leak-check=summary", "--num-callers=16",
                              "--error-exitcode=97", "--log-file=memcheck.log"]
                    if "AUDIT_LOADER" in os.environ:
                        prefix += [os.environ["AUDIT_LOADER"], "--library-path", os.environ["AUDIT_LIBRARY_PATH"]]
                argv = [*prefix, str(binary), *flags, str(trace)]
                result = subprocess.run(argv, cwd=work, env={**os.environ, **env},
                                        capture_output=True, text=True)
                detail = (work / "memcheck.log").read_text() if method == "memcheck" else ""
                rows.append(dict(label=label, env=env, argv=argv, exit_code=result.returncode,
                                 stdout=result.stdout, stderr=result.stderr, memcheck=detail))
        info = dict(revision=revision, tree=src_id, trace_sha256=digest(trace.read_bytes()),
                    method=method, instructions=instructions, build=build_info,
                    diagnostic_env={k: os.environ[k] for k in
                                    ("VALGRIND", "VALGRIND_LIB", "AUDIT_LOADER", "AUDIT_LIBRARY_PATH")
                                    if k in os.environ}, rows=rows)
    output.write_bytes(gzip.compress((json.dumps(info) + "\n").encode(), mtime=0))
    for row in rows:
        rc = row["exit_code"]
        print(row["label"], row["env"], f"exit={rc}", row["stderr"][-500:],
              *[l for l in row["memcheck"].splitlines() if "ERROR SUMMARY" in l])
        assert rc == (97 if method == "memcheck" and expected_defect else 0)
        assert counter(row["stdout"], "instructions") == instructions
        if method == "memcheck" and not expected_defect:
            assert "ERROR SUMMARY: 0 errors from 0 contexts" in row["memcheck"]
    if method == "perturb":
        for label, _ in variants:
            group = [r for r in rows if r["label"] == label]
            assert (len({r["stdout"] for r in group}) > 1) == expected_defect
            if not expected_defect:
                assert all(counter(r["stdout"], "CycWP") == 0 for r in group)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revision")
    parser.add_argument("method", choices=["asan", "perturb", "memcheck"])
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if not __debug__:
        parser.error("Python assertions are required")
    collect(args.revision, args.method, args.output)
