"""Offline integrity and cross-checks for the committed audit. Run from repository root."""
import gzip
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

root = Path.cwd()
audit = root / "audit"

def read(path):
    return gzip.decompress(path.read_bytes()) if path.suffix == ".gz" else path.read_bytes()

def records(path):
    return [json.loads(row) for row in read(path).splitlines()]

def digest(data):
    return hashlib.sha256(data).hexdigest()

def value(report, field):
    return int(re.search(r"^" + re.escape(field) + r"\s*[=:]\s*(\d+)$", report, re.M)[1])

subprocess.run(["git", "diff", "--exit-code", "2e66acc", "--", ".", ":!audit"], check=True)
subprocess.run([sys.executable, audit / "verification/provenance.py"], check=True)
subprocess.run([sys.executable, audit / "verification/verify_matrix.py"], check=True)
subprocess.run([sys.executable, audit / "predictors/check_evidence.py"], check=True)

for p in audit.rglob("*"):
    if not p.is_file():
        continue
    if p.name.endswith((".json", ".json.gz")):
        json.loads(read(p))
    elif p.name.endswith((".jsonl", ".jsonl.gz")):
        records(p)
    elif p.name.endswith(".gz"):
        read(p)
    elif p.suffix == ".md":
        for target in re.findall(r"\]\(([^\s)]+)\)", p.read_text()):
            if not target.startswith(("http://", "https://", "#")):
                assert (p.parent / target.split("#")[0]).exists(), (p, target)
print("All audit Markdown file links, gzip streams, JSON and JSONL parse.")

obs = audit / "cache/observations"
for row in json.loads((obs / "observations.json").read_text())["cases"]:
    for kind in ("stdout", "events"):
        assert digest(read(obs / f"{row['name']}.{kind}.gz")) == row[f"{kind}_sha256"]
hw = records(audit / "hardware/reports.jsonl.gz")
assert len(hw) == 16 and all(digest(r["stdout"].encode()) == r["sha256"] for r in hw)
timing = json.loads(read(audit / "timing/sensitivity.json.gz"))
assert digest((audit / "timing/defer.patch").read_bytes()) == timing[0]["patch_sha256"]
cycles = {(r["mode"],r["period"],r["deferred"]):value(r["stdout"],"cycles") for r in timing[1:]}
for mode, gains in (("core",(119,-247)), ("oracle",(865,255))):
    assert tuple(cycles[mode,0,d] - cycles[mode,64,d] for d in (False,True)) == gains
print("Cache observation hashes, 16 complete scheduler reports, timing-patch identity and signed pair effects agree.")

synth = records(audit / "simulation/runs.jsonl.gz")[1:]
mutant = records(audit / "simulation/tag-loss-runs.jsonl.gz")[1:]
assert len(synth) == 62 and all(r["returncode"] == 0 for r in synth)
assert len(mutant) == 32 and all(r["exit_code"] == 0 for r in mutant)
m = next(r for r in mutant if r["case"] == ["int","oracle",64,0] and r["repeat"] == 1)
assert [value(m["stdout"], f"Retry {k}") for k in ("issued","useful","L1 redundant","memory requests")] == [3560,0,0,0]
print("62 generated-trace executions and 32 handoff-fault executions verified. Fault erases enabled downstream outcomes.")
