"""Controlled initialization experiment for the specific x86-64 frozen v5 executable."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))
from parse_logs import parse

BINARY = "bin/cbp_runlts_v5"
FP = "cbp2025/sample_traces/fp/sample_fp_trace.gz"
EXPECTED_BINARY = "a2586fbf6da34759d408a03d2a2da22ea490987aa13e919f229447d5ed892378"
EXPECTED_TRACE = "2bb41fdbd05e67c4f2cc40edfab9a963d2d1c101b4492e7771bb5cc085d2ce2c"
FIELDS = ("instructions", "cond_misp", "bf_lookaheads", "bf_issued", "cycles")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def fingerprint(report):
    fields = parse(report)
    return [fields.get(name) for name in FIELDS]


def verify(doc):
    if doc["binary_sha256"] != EXPECTED_BINARY or doc["trace_sha256"] != EXPECTED_TRACE:
        raise ValueError("frozen executable or FP trace identity mismatch")
    groups = {}
    for row in doc["runs"]:
        report = row["stdout"]
        if row["returncode"] or digest(report.encode()) != row["stdout_sha256"]:
            raise ValueError(f"report failure in {row['case']}")
        if row["fill"] and row["stderr"].splitlines().count("audit_filled_allocations=1") != 1:
            raise ValueError("selective treatment did not match one allocation")
        fields = fingerprint(report)
        if fields != row["observed"] or fields[0] != "997741":
            raise ValueError("incomplete bundled FP run")
        groups.setdefault(row["case"], []).append(report)

    expected = {"plain": 4, "perturb85": 1, "perturb170": 1, "offset17": 1}
    for mode in ("core", "off", "bw20", "real-off"):
        expected.update({f"{mode}-{value}": 2 for value in (0, 1)})
    if {k: len(v) for k, v in groups.items()} != expected:
        raise ValueError("missing runs or unexpected coverage")
    for name, reports in groups.items():
        if name != "plain" and len(set(reports)) != 1:
            raise ValueError(f"fresh process mismatch in {name}")
    with gzip.open(ROOT / "results/retry_sample/frozen-runlts.jsonl.gz", "rt") as archive:
        next(archive)
        historical = {r["stdout"] for r in map(json.loads, archive)
                      if r["case"] == ["fp", "core", 0, 0]}
    if len(historical) != 2 or {groups["core-0"][0], groups["core-1"][0]} != historical:
        raise ValueError("controlled reports disagree with the complete historical reports")
    if groups["offset17"][0] in historical:
        raise ValueError("single-byte diagnostic did not reproduce a third family")
    for mode, field in (("off", 1), ("bw20", 4), ("real-off", 1)):
        if fingerprint(groups[f"{mode}-0"][0])[field] == fingerprint(groups[f"{mode}-1"][0])[field]:
            raise ValueError(f"expected sensitivity absent in {mode}")
    for name, group in groups.items():
        print(name, [fingerprint(r)[1:] for r in group])


def collect(dest):
    binary_sha = digest((ROOT / BINARY).read_bytes())
    trace_sha = digest((ROOT / FP).read_bytes())
    if (binary_sha, trace_sha) != (EXPECTED_BINARY, EXPECTED_TRACE):
        raise ValueError("input identity mismatch before intervention")
    doc = dict(binary_sha256=binary_sha, trace_sha256=trace_sha,
               host=platform.platform(), libc=platform.libc_ver(), fields=FIELDS, runs=[])
    with tempfile.TemporaryDirectory() as tmp:
        so = Path(tmp) / "fill.so"
        subprocess.run(["g++", "-fPIC", "-shared", "-std=c++17", "-O2",
                        "audit/predictors/allocation_fill.cc", "-o", str(so)], cwd=ROOT, check=True)
        for mode in ("core", "off", "bw20", "real-off"):
            flags = ["-N"] if mode == "real-off" else ["-b", "-N"]
            if mode in ("core", "bw20"):
                period = 64 if mode == "bw20" else 0
                flags += ["-B", "core", "-K", f"brtc=4096,mht=2048,width=4,probe={period}"]
            if mode == "bw20":
                flags += ["-W", "20"]
            configs = [(f"{mode}-{value}", {"AUDIT_FILL": str(value)}, None, 2)
                       for value in (0, 1)]
            if mode == "core":
                configs.extend([("offset17", {"AUDIT_FILL": "1", "AUDIT_OFFSET": "17",
                                              "AUDIT_LENGTH": "1"}, None, 1),
                                ("plain", {}, None, 4), ("perturb85", {}, "85", 1),
                                ("perturb170", {}, "170", 1)])
            argv = [BINARY, *flags, FP]
            for case, fill, perturb, repeats in configs:
                env = os.environ.copy()
                for key in ("LD_PRELOAD", "AUDIT_FILL", "AUDIT_OFFSET", "AUDIT_LENGTH",
                            "MALLOC_PERTURB_"):
                    env.pop(key, None)
                if fill:
                    env.update(LD_PRELOAD=str(so), **fill)
                if perturb:
                    env["MALLOC_PERTURB_"] = perturb
                for i in range(repeats):
                    result = subprocess.run(argv, cwd=ROOT, capture_output=True, env=env, check=True)
                    stdout = result.stdout.decode()
                    row = dict(case=case, fill=fill, malloc_perturb=perturb, argv=argv, repeat=i+1,
                               returncode=result.returncode, stdout=stdout, stderr=result.stderr.decode(),
                               stdout_sha256=digest(result.stdout), observed=fingerprint(stdout))
                    doc["runs"].append(row)
    dest.write_bytes(gzip.compress(json.dumps(doc).encode(), mtime=0))
    verify(doc)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group(required=True)
    actions.add_argument("--collect", type=Path, help="write fresh complete reports to this gzip file")
    actions.add_argument("--verify", type=Path, help="check the supplied archive offline")
    options = parser.parse_args()
    if options.collect:
        collect(options.collect)
    else:
        verify(json.loads(gzip.decompress(options.verify.read_bytes())))
