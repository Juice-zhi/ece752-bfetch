"""Measure the unqualified adapter in a disposable copy and test the release guard."""
import argparse
import gzip
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess
import sys
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[3]
PIN = "773a3bfdc48dd0144030ec2d8f9f683312fbe8ac"


def report(exe, trace, setting):
    argv = ["-b", "-N", "-B", "oracle", "-K",
            f"brtc=4096,mht=2048,width=4,probe=64,shadow={setting}", trace.name]
    r = subprocess.run([exe, *argv], cwd=trace.parent, text=True, capture_output=True)
    return dict(argv=argv, exit=r.returncode, stdout=r.stdout, stderr=r.stderr)


def main(native, output):
    native = native.resolve()
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp)
        trace = path / "phased.gz"
        subprocess.run([sys.executable, ROOT / "audit/predictors/loop_trace.py", trace, "phased"], check=True)
        raw = subprocess.check_output(["git", "archive", PIN, "cbp2025"], cwd=ROOT)
        with tarfile.open(fileobj=io.BytesIO(raw)) as t:
            t.extractall(path, filter="data")
        port = path / "cbp2025/lib/core_lookahead.h"
        before = "bool supports_isolated_observation() const { return false; }"
        after = before.replace("false", "true")
        text = port.read_text()
        assert text.count(before) == 1
        port.write_text(text.replace(before, after))
        build = subprocess.run(["make", "-j2", "cbp"], cwd=path / "cbp2025", text=True,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=True)
        mutant = path / "cbp2025/cbp"
        runs = {"release": [report(native, trace, mode) for mode in (0, 1, 2)],
                "false_attestation": [report(mutant, trace, mode) for mode in (0, 1, 2)]}
        assert runs["release"][0]["stdout"] == runs["false_attestation"][0]["stdout"]
        for row in runs["release"][1:]:
            assert row["exit"] != 0 and "observer-isolated" in row["stderr"] and "cycles       =" not in row["stdout"]
        misses = []
        for row in runs["false_attestation"]:
            assert row["exit"] == 0 and "Prefetches issued :0\n" in row["stdout"]
            misses.append(int(re.search(r"^CondDirect\s+\d+\s+(\d+)", row["stdout"], re.M)[1]))
        assert misses[0] != misses[1] and misses[1] == misses[2], misses
        print("Unqualified shadow 1 and 2 rejected. With false capability claim, conditional misses:", misses)
        if output:
            data = dict(revision=PIN, release_sha256=hashlib.sha256(native.read_bytes()).hexdigest(),
                        mutant_sha256=hashlib.sha256(mutant.read_bytes()).hexdigest(),
                        input_sha256=hashlib.sha256(trace.read_bytes()).hexdigest(),
                        build=build.stdout, substitution=[before, after], reports=runs, misses=misses)
            output.write_bytes(gzip.compress(json.dumps(data).encode(), mtime=0))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("binary", type=Path)
    p.add_argument("--raw", type=Path)
    a = p.parse_args()
    main(a.binary, a.raw)
