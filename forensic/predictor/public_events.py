"""Localize first allocation/prediction divergence in the reconstructed secondary reference."""
from pathlib import Path
import difflib
import gzip
import json
import os
import re
import shutil
import subprocess as sp
import sys
import hashlib
parent=Path(sys.argv[1]).resolve()
dest=Path(sys.argv[2]).resolve()
root=Path(__file__).resolve().parents[2]
shutil.copytree(parent/"repo",dest)
cc=dest/"my_cond_branch_predictor.cc"
s=cc.read_text()
assert "int NewlyDecay = 0, NewlyUseful = 4;" in s
s=s.replace("int NewlyDecay = 0, NewlyUseful = 4;","int NewlyDecay, NewlyUseful = 4;")
assert hashlib.sha256(s.encode()).hexdigest()=="dd673059e19faa9d6902490e6a2d511aec51092ed1de9e0b7568080b2d0590d5"
sig="        const int skip = (MYRANDOM() & 127) < 32 ? 1 : 0;"
assert s.count(sig)==1
cc.write_text(s.replace(sig,'''        static bool first = true;
        if (first) {
            fprintf(stderr,"alloc decay=%d useful=%d aggressive=%d modest=%d remaining=%d\\n",NewlyDecay,NewlyUseful,AggressiveAllocation,ModestAllocation,RestAllocations);
            first = false;
        }
'''+sig))
iface=dest/"cond_branch_predictor_interface.cc"
s=iface.read_text()
sig="    return cbp2025_RUNLTS.predict(seq_no, piece, pc);"
assert s.count(sig)==1
iface.write_text(s.replace(sig,'''    const bool direction=cbp2025_RUNLTS.predict(seq_no,piece,pc);
    fprintf(stderr,"call %lu %u %lx %lu %u\\n",seq_no,piece,pc,pred_cycle,direction);
    return direction;'''))
(dest/"cbp").unlink()
with (dest/"build.log").open('w') as log: sp.run(['make','-j1','cbp'],cwd=dest,check=True,stdout=log,stderr=sp.STDOUT)
fp=root/"cbp2025/sample_traces/fp/sample_fp_trace.gz"
records=[]
for value in (0,1):
    env=dict(LD_PRELOAD=str(parent/"fill-reference.so"),AUDIT_FILL=str(value),AUDIT_OFFSET="17",AUDIT_LENGTH="1")
    p=sp.run([dest/"cbp",fp],env=dict(os.environ,**env),capture_output=True,text=True,check=True)
    calls=[x.split() for x in p.stderr.splitlines() if x.startswith("call ")]
    print([x for x in p.stderr.splitlines() if x.startswith("alloc") or x.startswith("audit_")],flush=True)
    records.append(dict(elf_sha256=hashlib.sha256((dest/"cbp").read_bytes()).hexdigest(),env=env,argv=[str(dest/"cbp"),str(fp)],
                        stdout=p.stdout,stderr=p.stderr,exit=p.returncode,calls=calls))
for x,y in zip(records[0].pop("calls"),records[1].pop("calls")):
    if x[-1]!=y[-1]:
        assert x[1:4]==y[1:4]
        print("first differing predicted direction",x,y)
        break
else: raise AssertionError("No differing direction")
(dest/"public-events.json.gz").write_bytes(gzip.compress(json.dumps(records).encode(),mtime=0))
