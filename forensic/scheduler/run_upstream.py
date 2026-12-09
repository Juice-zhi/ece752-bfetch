"""Rebuild default CBP in scratch, run both bundled samples and compare stdout."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
REV = "607496629452740887dc1b90a46834cc90dda1e0"
p = argparse.ArgumentParser(description=__doc__)
p.add_argument("upstream", type=Path)
p.add_argument("scratch", type=Path, help="a new or empty scratch directory")
args = p.parse_args()
scratch = args.scratch.resolve()
upstream = args.upstream.resolve()
scratch.mkdir(parents=True, exist_ok=True)
if any(scratch.iterdir()):
    sys.exit("scratch directory must be empty")
manifest = {"upstream_revision": REV, "compiler":subprocess.check_output(["g++","--version"],text=True).splitlines()[0],"runs":[]}
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
for variant, parent in [("clean", None), ("observed","clean"), ("corrected","clean"), ("corrected-observed","corrected")]:
    work = scratch / variant
    if parent is None:
        work.mkdir()
        with subprocess.Popen(["git","-C",upstream,"archive",REV],stdout=subprocess.PIPE) as proc:
            subprocess.run(["tar","x","-C",work],stdin=proc.stdout,check=True)
            if proc.wait() != 0: raise RuntimeError("git archive failed")
    else:
        shutil.copytree(scratch / parent, work)
    if variant == "corrected":
        for change in ["index.patch","relocate.patch"]:
            subprocess.run(["git","apply",HERE/change],cwd=work,check=True)
    if "observed" in variant:
        subprocess.run([sys.executable,HERE/"instrument.py",work],check=True)
    # Upstream's archive is order-only in cbp's link rule. Relink explicitly.
    (work / "cbp").unlink(missing_ok=True)
    with (scratch / f"{variant}.build").open("wb") as log:
        subprocess.run(["make","-j2"],cwd=work,stdout=log,stderr=subprocess.STDOUT,check=True)
    for trace in ("int","fp"):
        args_run = ["./cbp",f"sample_traces/{trace}/sample_{trace}_trace.gz"]
        run = subprocess.run(args_run,cwd=work,capture_output=True,check=True)
        for name, content in [("stdout",run.stdout),("stderr",run.stderr)]:
            (scratch/f"{variant}.{trace}.{name}.gz").write_bytes(gzip.compress(content,mtime=0))
        manifest["runs"].append(dict(variant=variant,trace=trace,binary_sha256=sha(work/"cbp"),
            trace_sha256=sha(work/args_run[1]),argv=args_run,returncode=run.returncode,
            stdout_sha256=hashlib.sha256(run.stdout).hexdigest()))
# Zero-width reporting contract, fresh process. Avoid writing a core.
import resource
resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
for option in ("-M","-A"):
    args_run = ["./cbp",option,"0","sample_traces/int/sample_int_trace.gz"]
    run = subprocess.run(args_run,cwd=scratch/"clean",capture_output=True)
    (scratch/f"zero{option}.stderr").write_bytes(run.stderr)
    manifest["runs"].append(dict(variant="zero",argv=args_run,returncode=run.returncode))
(scratch/"manifest.json").write_text(json.dumps(manifest,indent=2)+"\n")
