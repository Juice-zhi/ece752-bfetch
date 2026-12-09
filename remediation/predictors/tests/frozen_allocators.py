"""Compare glibc and jemalloc on a pinned FP prefix, with and without targeted fills."""
import argparse
import gzip
import json
import os
from pathlib import Path
import subprocess
import tempfile

from frozen_reports import BINARY, EXPECTED_BINARY, EXPECTED_TRACE, FP, ROOT, digest, fingerprint


def verify(doc):
    assert doc["binary_sha256"] == EXPECTED_BINARY and doc["trace_sha256"] == EXPECTED_TRACE
    assert len(doc["runs"]) == 18
    expected = {(a, c, t, i) for a, c in (("glibc", None), ("jemalloc", "junk:false"), ("jemalloc", "junk:true"))
                for t in (None, "0", "1") for i in (1, 2)}
    for row in doc["runs"]:
        expected.remove((row["allocator"], row["conf"], row["target"], row["repeat"]))
        assert row["returncode"] == 0 and digest(row["stdout"].encode()) == row["stdout_sha256"]
        values = fingerprint(row["stdout"])
        assert values[0] == "10000" and values == row["observed"]
        if row["target"] is not None:
            assert row["stderr"].splitlines().count("audit_filled_allocations=1") == 1
            assert values[1:] == (["55", "651", "375", "9026"] if row["target"] == "0"
                                  else ["52", "653", "387", "9026"])
    assert not expected


def run(jemalloc, output):
    if (digest((ROOT / BINARY).read_bytes()), digest((ROOT / FP).read_bytes())) != (EXPECTED_BINARY, EXPECTED_TRACE):
        raise ValueError("frozen input identity mismatch")
    runs = []
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        prefix, fill = tmp / "fp10k.gz", tmp / "fill.so"
        subprocess.run(["python3", "audit/predictors/trace_prefix.py", FP, "10000", str(prefix)],
                       cwd=ROOT, check=True)
        subprocess.run(["g++", "-O2", "-shared", "-fPIC", "audit/predictors/allocation_fill.cc",
                        "-o", str(fill)], cwd=ROOT, check=True)
        argv = [BINARY, "-b", "-N", "-B", "core", "-K", "brtc=4096,mht=2048,width=4,probe=0", str(prefix)]
        for allocator, conf in (("glibc", None), ("jemalloc", "junk:false"), ("jemalloc", "junk:true")):
            for target in (None, "0", "1"):
                env = os.environ.copy()
                for key in ("LD_PRELOAD", "MALLOC_CONF", "MALLOC_PERTURB_", "AUDIT_FILL", "AUDIT_OFFSET", "AUDIT_LENGTH"):
                    env.pop(key, None)
                libraries = []
                if target is not None:
                    libraries.append(str(fill))
                    env["AUDIT_FILL"] = target
                if conf:
                    env["MALLOC_CONF"] = conf
                    libraries.append(str(jemalloc))
                if libraries:
                    env["LD_PRELOAD"] = ":".join(libraries)
                for rep in (1, 2):
                    r = subprocess.run(argv, cwd=ROOT, env=env, capture_output=True, check=True)
                    stdout, stderr = r.stdout.decode(), r.stderr.decode()
                    fields = fingerprint(stdout)
                    if fields[0] != "10000" or (target and stderr.count("audit_filled_allocations=1") != 1):
                        raise ValueError((argv, fields, stderr))
                    runs.append(dict(allocator=allocator, conf=conf, target=target, repeat=rep,
                                     argv=argv, env={k: env[k] for k in ("LD_PRELOAD", "MALLOC_CONF", "AUDIT_FILL")
                                                     if k in env}, returncode=r.returncode, observed=fields,
                                     stdout=stdout, stderr=stderr, stdout_sha256=digest(r.stdout)))
                print(allocator, conf, target, runs[-2]["observed"], runs[-1]["observed"])
        result = dict(binary_sha256=EXPECTED_BINARY, trace_sha256=EXPECTED_TRACE,
                      prefix_sha256=digest(prefix.read_bytes()), jemalloc_sha256=digest(jemalloc.read_bytes()),
                      runs=runs)
    verify(result)
    output.write_bytes(gzip.compress(json.dumps(result).encode(), mtime=0))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--library", type=Path, help="collect fresh runs using this libjemalloc.so")
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    if args.library:
        run(args.library.resolve(), args.archive)
    else:
        verify(json.loads(gzip.decompress(args.archive.read_bytes())))
