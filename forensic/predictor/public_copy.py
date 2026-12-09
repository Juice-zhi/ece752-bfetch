"""Reconstruct the external benchmark's reference version; it is a secondary distribution."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess as sp
import sys

root=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(root/"scripts"))
from parse_logs import parse
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument("clone",type=Path)
parser.add_argument("scratch",type=Path)
a=parser.parse_args()
dest=a.scratch.resolve()
dest.mkdir(parents=True,exist_ok=False)
repo=a.clone.resolve()
rev="1867a902b24a3a89e8c1ede73f76c28d1f102c3c"
prefix="tasks/problems/Arch/runlts_predictor"
# Read exactly these blobs. A partial clone's git-archive may prefetch unrelated trees.
source=dest/"repo"
listing=sp.check_output(["git","-C",repo,"ls-tree","-rz",rev,prefix+"/repo",prefix+"/judge/reference.patch"])
for row in listing.split(b"\0"):
    if not row: continue
    meta,path=row.split(b"\t"); _,kind,blob=meta.decode().split()
    short=Path(path.decode()).relative_to(prefix)
    target=dest/short
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_bytes(sp.check_output(["git","-C",repo,"cat-file","blob",blob]))
with (dest/"judge/reference.patch").open("rb") as patch:
    sp.run(["patch","-p1"],cwd=source,stdin=patch,check=True)
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
cc=source/"my_cond_branch_predictor.cc"
assert sha(cc)=="dd673059e19faa9d6902490e6a2d511aec51092ed1de9e0b7568080b2d0590d5"
print("Patched source sha256",sha(cc),flush=True)
fp=root/"cbp2025/sample_traces/fp/sample_fp_trace.gz"
reports=[]
for mode in ["reference","reset-decay"]:
    if mode=="reset-decay":
        old="int NewlyDecay, NewlyUseful = 4;"
        s=cc.read_text()
        assert s.count(old)==1
        cc.write_text(s.replace(old,"int NewlyDecay = 0, NewlyUseful = 4;"))
        (source/"my_cond_branch_predictor.o").unlink()
        (source/"cbp").unlink()
    with (dest/(mode+"-build.log")).open('w') as log:
        sp.run(["make","-j1","cbp"],cwd=source,stdout=log,stderr=sp.STDOUT,check=True)
    binary=dest/("cbp-"+mode)
    shutil.copy(source/"cbp",binary)
    dis=sp.check_output(["objdump","-dC",binary],text=True)
    setup=dis.split("<CBP2025_RUNLTS::setup()>:\n")[1].split("\n\n")[0]
    size=int(re.search(r'mov\s+\$(0x[0-9a-f]+),%edi',setup).group(1),16)
    assert 'operator new(unsigned long)' in setup[:1600]
    code=(root/"audit/predictors/allocation_fill.cc").read_text().replace("size == 0x61a8","size == "+str(size))
    (dest/"fill.cc").write_text(code)
    so=dest/("fill-"+mode+".so")
    sp.run(["g++","-shared","-fPIC","-O2",dest/"fill.cc","-o",so],check=True)
    for byte in [0,1]:
        env=dict(LD_PRELOAD=str(so),AUDIT_FILL=str(byte),AUDIT_OFFSET='17',AUDIT_LENGTH='1')
        p=sp.run([binary,fp],env=dict(os.environ,**env),capture_output=True,text=True,check=True)
        assert "audit_filled_allocations=1" in p.stderr
        fields=parse(p.stdout)
        print(mode,size,byte,fields["cond_misp"],fields["cycles"],flush=True)
        reports.append(dict(mode=mode,preconstruction_byte17=byte,size=size,sha256=sha(binary),trace_sha256=sha(fp),
                            source_sha256=sha(cc),fill_sha256=sha(so),env=env,cmd=[str(binary),str(fp)],
                            exit=p.returncode,stdout=p.stdout,stderr=p.stderr))
        (dest/"public-copy.json.gz").write_bytes(gzip.compress(json.dumps(reports).encode(),mtime=0))
