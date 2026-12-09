"""Counterfactual for the zero-width configuration/reporting inconsistency."""
from pathlib import Path
import gzip
import hashlib
import json
import resource
import shutil
import subprocess
import sys

if len(sys.argv)!=3: raise SystemExit("zero_width.py CLEAN_EXPORT NEW_DIRECTORY")
clean,work=map(Path,sys.argv[1:])
shutil.copytree(clean,work)
source=work/"lib/uarchsim.cc"
s=source.read_text()
for name in ("NUM_LDST_LANES","NUM_ALU_LANES"):
    statement=f"   assert({name} > 0);"
    assert s.count(statement)==1
    s=s.replace(statement,"")
source.write_text(s)
(work/"cbp").unlink()
with (work/"build.log").open("wb") as log:
    subprocess.run(["make","-j2","cbp"],cwd=work,check=True,stdout=log,stderr=subprocess.STDOUT)
resource.setrlimit(resource.RLIMIT_CORE,(0,0))
for opts in ([],["-M","0"],["-A","0"]):
    argv=["./cbp",*opts,"sample_traces/int/sample_int_trace.gz"]
    run=subprocess.run(argv,cwd=work,check=True,capture_output=True)
    name="-".join(opts) if opts else "default"
    (work/f"{name}.stdout.gz").write_bytes(gzip.compress(run.stdout,mtime=0))
    print(json.dumps({"argv":argv,"binary_sha256":hashlib.sha256((work/"cbp").read_bytes()).hexdigest(),
        "returncode":run.returncode,"default_matches_clean":(run.stdout==gzip.decompress((clean.parent/"clean.int.stdout.gz").read_bytes())) if not opts else None,
        "fields":[v.strip() for v in run.stdout.decode().splitlines() if "unbounded" in v or "cycles       =" in v]}))
