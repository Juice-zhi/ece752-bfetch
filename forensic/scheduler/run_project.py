"""Make pristine project exports and ledger-observed original/correction builds."""
from pathlib import Path
import argparse
import hashlib
import gzip
import json
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
p = argparse.ArgumentParser(description=__doc__)
p.add_argument("project", type=Path)
p.add_argument("scratch", type=Path)
args = p.parse_args()
repo = args.project.resolve()
scratch = args.scratch.resolve()
scratch.mkdir(parents=True,exist_ok=True)
if any(scratch.iterdir()): sys.exit("scratch directory must be empty")
manifest = []
revs = {"import":"9dd961f14ff42f6145f684d0d5489df379c98d49", "audit":"0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb"}
for name, rev in revs.items():
    work = scratch/name
    work.mkdir()
    with subprocess.Popen(["git","-C",repo,"archive",rev,"cbp2025"],stdout=subprocess.PIPE) as proc:
        subprocess.run(["tar","x","--strip-components=1","-C",work],stdin=proc.stdout,check=True)
        if proc.wait(): raise RuntimeError("git archive failed")
    subprocess.run([sys.executable,HERE/"instrument.py",work],check=True)
    for arm in (["original"] if name=="import" else ["original","corrected"]):
        if arm=="corrected":
            for patch in ("index","relocate"):
                subprocess.run(["git","apply",HERE/(patch+".patch")],cwd=work,check=True)
        (work/"cbp").unlink(missing_ok=True)
        with (scratch/f"{name}-{arm}.build").open("wb") as log:
            subprocess.run(["make","-j2","cbp"],cwd=work,check=True,stdout=log,stderr=subprocess.STDOUT)
        exe=hashlib.sha256((work/"cbp").read_bytes()).hexdigest()
        # Default upstream-shaped control; matched ideal-main-frontend no-stride
        # controls isolate enabling B-Fetch. W20 reproduces the audit's FP pair.
        for case, trace, options in [
            ("default-int","int",[]),
            ("off-fp","fp",["-b","-N","-W","20"]),
            ("p0-fp","fp",["-b","-N","-W","20","-B","oracle","-K","brtc=4096,mht=2048,width=4,probe=0"]),
            ("p64-fp","fp",["-b","-N","-W","20","-B","oracle","-K","brtc=4096,mht=2048,width=4,probe=64"]),
        ]:
            tracepath=f"sample_traces/{trace}/sample_{trace}_trace.gz"
            argv=["./cbp",*options,tracepath]
            run=subprocess.run(argv,capture_output=True,cwd=work,check=True)
            for stream, content in [("stdout",run.stdout),("stderr",run.stderr)]:
                (scratch/f"{name}-{arm}-{case}.{stream}.gz").write_bytes(gzip.compress(content,mtime=0))
            manifest.append(dict(variant=name+"-"+arm,case=case,revision=rev,argv=argv,binary_sha256=exe,
                trace_sha256=hashlib.sha256((work/tracepath).read_bytes()).hexdigest(),returncode=run.returncode))
(scratch/"manifest.json").write_text(json.dumps(manifest,indent=2)+"\n")
