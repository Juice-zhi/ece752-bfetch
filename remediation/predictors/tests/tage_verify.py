"""Compile independent directed tests, compare fresh processes and exercise fault controls."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[3]
TESTS = Path(__file__).resolve().parent
BASE = "0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb"
HEADER = "cbp2016_tage_sc_l.h"


def verify(work, records, memcheck):
    compiler = os.environ.get("CXX", "g++")

    def run(args, *, env=None, expected=0):
        print("+", *args, flush=True)
        e = os.environ.copy()
        e.update(env or {})
        proc = subprocess.run(args, cwd=ROOT, env=e, capture_output=True, text=True)
        records.append(dict(argv=list(map(str, args)), env=env or {},
                            stdout=proc.stdout, stderr=proc.stderr, status=proc.returncode))
        if proc.returncode != expected:
            raise RuntimeError(f"unexpected exit {proc.returncode}\n{proc.stdout}\n{proc.stderr}")
        return proc.stdout

    def build(label, source, include, *flags):
        binary = work / label
        run([compiler, "-std=c++17", *flags, "-I", str(include), str(TESTS / source), "-o", str(binary)])
        records[-1]["binary_sha256"] = hashlib.sha256(binary.read_bytes()).hexdigest()
        return str(binary)

    run([compiler, "--version"])
    before = work / "original"
    before.mkdir()
    blob = run(["git", "show", f"{BASE}:cbp2025/{HEADER}"])
    # The exact header is already in Git. Keep the identity in the transcript.
    records[-1]["stdout"] = ""
    records[-1]["header_sha256"] = hashlib.sha256(blob.encode()).hexdigest()
    (before / HEADER).write_text(blob)
    run([build("baseline", "tage_before.cc", before, "-O2")])
    current = ROOT / "cbp2025"
    log = None
    for flags in (["-O2", "-g"], ["-O0"], ["-O3", "-DNDEBUG"],
                  ["-O1", "-g", "-fsanitize=address,undefined", "-fno-omit-frame-pointer",
                   "-fno-sanitize-recover=all", "-no-pie"]):
        binary = build("candidate" + flags[0][1:], "tage_states.cc", current, *flags)
        for fill in ([0, 85, 170] if flags[0] == "-O2" else [85]):
            env = dict(MALLOC_PERTURB_=str(fill))
            output = run([binary], env=env)
            if log is not None and log != output:
                raise ValueError("fresh-process/configuration stdout mismatch")
            log = output
    if memcheck:
        # Optional private Valgrind + matching loader, as in audit/predictors/memcheck.sh.
        loader = os.environ.get("AUDIT_LOADER")
        runner = ([loader, "--library-path", os.environ["AUDIT_LIBRARY_PATH"]] if loader else [])
        run([os.environ.get("VALGRIND", "valgrind"), "--tool=memcheck", "--track-origins=yes",
             "--leak-check=full", "--errors-for-leak-kinds=definite", "--error-exitcode=99",
             *runner, str(work / "candidateO2")])

    # Compile independent broken copies. One leaks the evolved stream at push;
    # one clobbers fetch scratch at read. The unmodified test must reject both.
    production = (current / HEADER).read_text()
    for fault, marker, replacement, diagnostic in [
        ("shared-seed", "walk.scratch.HistoryUpdate(pc, brtype, taken, taken, next_pc, walk.hist);",
         "walk.scratch.HistoryUpdate(pc, brtype, taken, taken, next_pc, walk.hist);\n"
         "            const_cast<cbp_hist_t&>(active_hist).seed = walk.hist.seed;",
         "private push changed architecture"),
        ("shared-scratch", "return walk.scratch.predict(pc, walk.hist);",
         "const bool direction = walk.scratch.predict(pc, walk.hist);\n"
         "            const_cast<TagePrediction&>(scratch) = walk.scratch;\n"
         "            return direction;",
         "private prediction changed architecture"),
    ]:
        altered = work / fault
        altered.mkdir()
        if production.count(marker) != 1:
            raise ValueError(f"fault fixture requires review of {marker!r}")
        (altered / HEADER).write_text(production.replace(marker, replacement))
        binary = build("fault-" + fault, "tage_states.cc", altered, "-O2")
        run([binary], expected=1)
        if diagnostic not in records[-1]["stderr"]:
            raise ValueError(f"fault was not detected by intended assertion: {diagnostic}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", type=Path,
                        help="write gzip JSON with complete compiler and process output")
    parser.add_argument("--memcheck", action="store_true")
    args = parser.parse_args()
    records = []
    with tempfile.TemporaryDirectory(prefix="task3b-tage-") as tmp:
        try:
            verify(Path(tmp), records, args.memcheck)
        finally:
            if args.record:
                hashes = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in
                          [ROOT / "cbp2025" / HEADER, *sorted(TESTS.glob("tage*"))] if p.is_file()}
                data = {"base": BASE, "sources_sha256": hashes, "commands": records}
                args.record.write_bytes(gzip.compress(json.dumps(data).encode(), mtime=0))
    print("passed baseline witness, isolation, reset, process/build controls and injected failures")


if __name__ == "__main__":
    main()
