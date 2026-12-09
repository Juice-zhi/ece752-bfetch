"""Measure pre-construction history bytes reaching the first SC lookup in the secondary reference."""
import gzip
import json
import os
from pathlib import Path
import re
import shutil
import subprocess as sp
import sys
import hashlib
root=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(root/"scripts"))
from parse_logs import parse
src=Path(sys.argv[1]).resolve()
dst=Path(sys.argv[2]).resolve()
shutil.copytree(src/"repo",dst)
fill=(src/"fill.cc").read_text().replace("static unsigned matches;",'extern "C" { void *public_history_allocation = nullptr; }\nstatic unsigned matches;').replace("++matches;","++matches; public_history_allocation=storage;")
(dst/"fill.cc").write_text(fill)
sp.run(["g++","-std=c++17","-O2","-fPIC","-shared",dst/"fill.cc","-o",dst/"hist.so"],check=True)
p=dst/"my_cond_branch_predictor.cc"
s=p.read_text()
assert s.count('int NewlyDecay = 0, NewlyUseful = 4;')==1
s=s.replace("namespace nRUNLTS {",'extern "C" {extern void *public_history_allocation __attribute__((weak));}\nnamespace nRUNLTS {',1)
after='        init_histories(active_hist);'
s=s.replace(after,after+'''
        auto base = reinterpret_cast<uintptr_t>(public_history_allocation);
        fprintf(stderr,"OFFSETS fphist=%lu bytes=%zu calls=%lu bytes=%zu\\n",
          reinterpret_cast<uintptr_t>(&active_hist.fphist)-base,sizeof(active_hist.fphist),
          reinterpret_cast<uintptr_t>(&active_hist.C_hist)-base,sizeof(active_hist.C_hist));''')
before='        pv.LSUM += path_GEHL_components.get_weighted_value(PC, hist_to_use.fphist, {});'
assert s.count(before)==1
s=s.replace(before,'''        static bool first_read=true;
        if (first_read) {
            fprintf(stderr,"FIRST_SC pc=%lx fphist=%lu callhist=%lu\\n",PC,hist_to_use.fphist,hist_to_use.call_stack_hist());
            first_read=false;
        }
'''+before)
records=[]
offsets={}
for mode in ["observed","reset-both"]:
    if mode=="reset-both":
        s=s.replace("uint64_t fphist;","uint64_t fphist = 0;").replace("sCallStack::FeatureSize> C_hist;","sCallStack::FeatureSize> C_hist{};")
    p.write_text(s)
    for f in ("cbp","my_cond_branch_predictor.o"):
        (dst/f).unlink(missing_ok=True)
    with (dst/(mode+".log")).open("w") as log: sp.run(["make","-j1","cbp"],cwd=dst,stdout=log,stderr=sp.STDOUT,check=True)
    for field in ["zero","fphist","calls"]:
        offset,length=(0,0) if field=="zero" else offsets[field]
        env=dict(LD_PRELOAD=str(dst/"hist.so"),AUDIT_FILL='1',AUDIT_OFFSET=str(offset),AUDIT_LENGTH=str(length))
        fp=root/"cbp2025/sample_traces/fp/sample_fp_trace.gz"
        result=sp.run([dst/"cbp",fp],env=dict(os.environ,**env),capture_output=True,text=True,check=True)
        assert "audit_filled_allocations=1" in result.stderr
        a,b,c,d=map(int,re.search(r"OFFSETS fphist=(\d+) bytes=(\d+) calls=(\d+) bytes=(\d+)",result.stderr).groups())
        offsets.update(fphist=(a,b),calls=(c,d))
        data=parse(result.stdout)
        print(mode,field,offset,length,result.stderr.split("FIRST_SC ")[1].splitlines()[0],data['cond_misp'],data['cycles'],flush=True)
        records.append(dict(mode=mode,field=field,cmd=[str(dst/"cbp"),str(fp)],env=env,elf_sha256=hashlib.sha256((dst/"cbp").read_bytes()).hexdigest(),
                            source_sha256=hashlib.sha256(s.encode()).hexdigest(),exit=result.returncode,stdout=result.stdout,stderr=result.stderr))
        (dst/"public-histories.json.gz").write_bytes(gzip.compress(json.dumps(records).encode(),mtime=0))
