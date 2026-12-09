"""Cross store lookup time with an independently coded absolute-cycle scheduler on official samples."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

p=argparse.ArgumentParser(description=__doc__)
p.add_argument("grant_build",type=Path)
p.add_argument("new_work",type=Path)
p.add_argument("output",type=Path)
a=p.parse_args()
src=a.new_work.resolve()
shutil.copytree(a.grant_build,src)
path=src/"lib/uarchsim.cc"
before=path.read_text()
old="L1.access(exec_cycle, true, inst->addr);"
assert before.count(old)==1
path.write_text(before.replace(old,"L1.access(std::getenv(\"STORE_AT_RETIRE\") ? MAX(exec_cycle, (window.empty() ? 0 : window.back().retire_cycle)) : exec_cycle, true, inst->addr);"))
subprocess.run(["make","-C","lib"],cwd=src,check=True)
wrappers="_ZN17resource_scheduleC1Em,_ZN17resource_schedule8scheduleEmm,_ZN17resource_schedule12try_scheduleEm".split(",")
subprocess.run(["g++","-o","factor","grants.o","cond_branch_predictor_interface.o","my_cond_branch_predictor.o","-Wl,"+",".join("--wrap="+s for s in wrappers),"-Llib","-lcbp","-lz"],cwd=src,check=True)
data={"binary_sha256":hashlib.sha256((src/"factor").read_bytes()).hexdigest(),"cells":[]}
for tr in ("int","fp"):
    for absolute in (False,True):
        for retire in (False,True):
            env={k:v for k,v in os.environ.items() if k not in ("ABSOLUTE_REFERENCE","STORE_AT_RETIRE")}
            if absolute: env["ABSOLUTE_REFERENCE"]="1"
            if retire: env["STORE_AT_RETIRE"]="1"
            trace=f"sample_traces/{tr}/sample_{tr}_trace.gz"
            r=subprocess.run(["./factor",trace],cwd=src,env=env,capture_output=True,text=True,check=True)
            if not retire:
                assert r.stdout==(src/f"{tr}.{'reference' if absolute else 'stock'}").read_text()
            print(tr,absolute,retire,next(l.strip() for l in r.stdout.splitlines() if '50 Perc' in l),flush=True)
            data["cells"].append(dict(trace=trace,absolute=absolute,retire=retire,stdout=r.stdout,stderr=r.stderr))
a.output.write_bytes(gzip.compress(json.dumps(data).encode(),mtime=0))
