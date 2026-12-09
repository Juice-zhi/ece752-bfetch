"""Record every selected invocation, including the documented perfect-core failure."""
from pathlib import Path
import argparse
import gzip
import hashlib
import json
import os
import resource
import subprocess as sp
import sys

root=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(root/"scripts"))
from parse_logs import parse
ap=argparse.ArgumentParser()
ap.add_argument("suite",choices=["reports","observation","project","deferred"])
ap.add_argument("builds",type=Path)
ap.add_argument("observed",type=Path)
ap.add_argument("output",type=Path)
a=ap.parse_args()
out=a.output.resolve()
out.mkdir(exist_ok=True,parents=True)
resource.setrlimit(resource.RLIMIT_CORE,(0,0))
records=[]
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def run(name,binary,options,trace,env=None):
    env=env or {}
    cmd=list(map(str,[binary,*options,trace]))
    p=sp.run(cmd,env=dict(os.environ,**env),capture_output=True)
    stdout,stderr=[s.decode(errors="replace") for s in (p.stdout,p.stderr)]
    record=dict(name=name,argv=cmd,env=env,binary_sha256=sha(binary),trace_sha256=sha(trace),
                exit=p.returncode,stdout=stdout,stderr=stderr)
    data=parse(stdout)
    print(name,p.returncode,*(data[k] for k in ("instructions","cycles","cyc_wp","cond_misp","bf_issued")),stderr[:180],flush=True)
    records.append(record)
    (out/(a.suite+".json.gz")).write_bytes(gzip.compress(json.dumps(records).encode(),mtime=0))
fp=root/"cbp2025/sample_traces/fp/sample_fp_trace.gz"
integer=root/"cbp2025/sample_traces/int/sample_int_trace.gz"
prefix=out/"fp10k.gz"
sp.run([sys.executable,root/"audit/predictors/trace_prefix.py",fp,"10000",prefix],check=True)
opts=["-b","-N","-B","core","-K","brtc=4096,mht=2048,width=4,probe=64"]
phased=out/"phased.gz"
sp.run([sys.executable,root/"audit/predictors/loop_trace.py",phased,"phased"],check=True)
if a.suite=="reports":
    for v in ["earliest","upstream-607","upstream-reset"]:
        binary=a.builds/v/"cbp"
        for fill in ["0","85","170"]:
            run(v+"-default-"+fill,binary,[],fp,dict(MALLOC_PERTURB_=fill))
        run(v+"-perfect",binary,["-b"],prefix)
elif a.suite=="observation":
    binary=a.observed/"cbp"
    for name,trace in [("fp",fp),("int",integer)]:
        for flag in ["stock","FORENSIC_RESTORE_SEED","FORENSIC_FULL_ARF"]:
            run(name+"-"+flag,binary,opts,trace,{} if flag=="stock" else {flag:"1"})
    for shadow in [0,1]:
        for flag in ["stock","FORENSIC_RESTORE_SEED"]:
            run(f"phased-{shadow}-{flag}",binary,["-b","-N","-B","oracle","-K",f"brtc=4096,mht=2048,width=4,probe=64,shadow={shadow}"],phased,{} if flag=="stock" else {flag:"1"})
elif a.suite=="deferred":
    for name,trace in [("fp",fp),("int",integer)]:
        run(name+"-deferred",a.observed/"cbp",opts,trace)
else:
    for v in ["import","revised"]:
        binary=a.builds/v/"cbp"
        run(v+"-perfect",binary,["-b"],prefix)
        for name,trace in [("fp",fp),("int",integer)]:
            run(v+"-"+name,binary,opts,trace)
