"""From repository root: python3 audit/verification/provenance.py [local-handoff.tar.gz]."""
import csv
import gzip
import hashlib
import io
import json
import subprocess
import sys
import tarfile
from pathlib import Path

base = "1700180f864a2bc9a36183a3c2252bf6605d7f79"
impl = "131fb6204a4ab1305c928ee29dc9df294fe3e66d"
evid = "2e66acc75fe64261ed25cd164c0432658b31a84f"
sample = Path("results/retry_sample")
def git(*cmd):
    return subprocess.check_output(["git", *cmd])

def sha(data):
    return hashlib.sha256(data).hexdigest()

for commit, parent, manifest, count in (
    (impl, base, "implementation", 50), (evid, impl, "supplement", 2)
):
    assert git("rev-parse", commit + "^").decode().strip() == parent
    paths = git("diff", "--name-status", parent, commit)
    assert paths == Path(f"audit/verification/{manifest}-paths.tsv").read_bytes()
    assert len(paths.splitlines()) == count
    print(f"{manifest} {parent}..{commit} {count} paths")

manifest = json.loads((sample / "build.json").read_text())
for p, digest in manifest["revised_file_sha256_at_build"].items():
    assert sha(git("show", f"{evid}:{p}")) == digest
print("6 changed simulator source hashes agree with historical build manifest")
if len(sys.argv) > 1:
    handoff = Path(sys.argv[1])
    print("Local historical handoff SHA-256", sha(handoff.read_bytes()))
    assert sha(handoff.read_bytes()) == "6bf6cfc03eea1d6e3b8c41bb8c22a106823dd2fce5e06ebe8b354e0f308ab7b3"
    with tarfile.open(handoff) as archive:
        rows = list(csv.DictReader(io.StringIO(archive.extractfile("inventory.csv").read().decode())))
        def member(name):
            row, = (r for r in rows if r["suggested_path"] == name)
            data = archive.extractfile(row["stored_path"]).read()
            assert sha(data) == row["sha256"]
            return data
        payload = member("simulations/onboarding/bfetch/runlts/int/sample_int_trace.log")
        assert payload == (sample / "supplement/int-stride-on.log").read_bytes()
        print("Stride-on INT log agrees byte for byte", sha(payload))
        with gzip.open(sample / "frozen-runlts.jsonl.gz", "rt") as f:
            logs = [json.loads(line) for line in f][1:]
        fp = {r["stdout"].encode(): r["repeat"] for r in logs if r["case"] == ["fp", "core", 0, 0]}
        order = [fp[member(f"simulations/tmp.ONfLuSjMPQ/on-{i}.log")] for i in range(1, 7)]
        assert order == [1, 1, 2, 1, 2, 1]
        print("Six inventory-mapped historical FP logs match frozen repeat numbers", order)
