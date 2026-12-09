"""Transfer candidate history offsets from secondary reconstruction to the larger frozen v5 allocation."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import subprocess as sp
import sys
root=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(root/"scripts"))
from parse_logs import parse
so=Path(sys.argv[1]).resolve()
dest=Path(sys.argv[2]).resolve()
binary=root/"bin/cbp_runlts_v5"
trace=root/"cbp2025/sample_traces/fp/sample_fp_trace.gz"
records=[]
for offset,length in [(0,0),(9952,8),(12264,64)]:
    env=dict(LD_PRELOAD=str(so),AUDIT_FILL="1",AUDIT_OFFSET=str(offset),AUDIT_LENGTH=str(length))
    cmd=list(map(str,[binary,"-b","-N",trace]))
    r=sp.run(cmd,env=dict(os.environ,**env),text=True,capture_output=True,check=True)
    assert "audit_filled_allocations=1" in r.stderr
    print(offset,length,parse(r.stdout)["cond_misp"],flush=True)
    records.append(dict(offset=offset,length=length,env=env,argv=cmd,exit=r.returncode,stdout=r.stdout,stderr=r.stderr,
                        elf_sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),so_sha256=hashlib.sha256(so.read_bytes()).hexdigest()))
dest.write_bytes(gzip.compress(json.dumps(records).encode(),mtime=0))
