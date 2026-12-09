"""Identify the exact branch-penalty deltas and first conflicting demand uops.

Run after run_upstream.py, with its scratch as input. Source edits affect copied
exports only. The selected ranges cover the first documented LDST capacity
disagreement on each bundle. Every conditional wrong-path contribution is kept.
"""
from pathlib import Path
import argparse
import gzip
import hashlib
import shutil
import subprocess
import json

p=argparse.ArgumentParser(description=__doc__)
p.add_argument("builds",type=Path)
p.add_argument("output",type=Path)
args=p.parse_args()
out=args.output.resolve()
out.mkdir(parents=True,exist_ok=False)
by_arm={}
for arm in ("clean","corrected"):
    work=out/arm
    shutil.copytree(args.builds/arm,work)
    f=work/"lib/uarchsim.cc"
    s=f.read_text()
    def hook(after,code):
        global s
        assert s.count(after)==1,after
        s=s.replace(after,after+"\n"+code)
    hook("// Schedule an execution lane. -> earliest an execution lane is available",'''   const uint64_t audit_requested = exec_cycle;''')
    hook("const uint64_t agen_cycle = is_mem(inst->insn_class) ? (exec_cycle + 1) : UINT64_MAX;",'''   const uint64_t audit_granted = exec_cycle;''')
    hook("assert(window.size() <= window_capacity);",'''   if ((seq_no >= 5608 && seq_no <= 5620) || (seq_no >= 1349 && seq_no <= 1355)) {
       fprintf(stderr,"UOP %lu %lx %s %lu %lu %lu %lu %lu %lu\\n",
           seq_no,inst->pc,cInfo[static_cast<uint8_t>(inst->insn_class)],
           fetch_cycle,audit_requested,audit_granted,agen_cycle,exec_cycle,window.back().retire_cycle);
   }''')
    hook("BP.update_cycles_on_wrong_path(fetch_cycle - predict_cycle);",'''       fprintf(stderr,"MISP %lu %lx %d %lu %lu %lu\\n",seq_no,inst->pc,
               int(is_cond_br(inst->insn_class)),predict_cycle,fetch_cycle,fetch_cycle-predict_cycle);''')
    f.write_text(s)
    (work/"cbp").unlink()
    with (out/f"{arm}.build").open("wb") as log:
        subprocess.run(["make","-j2","cbp"],cwd=work,stdout=log,stderr=subprocess.STDOUT,check=True)
    for trace in ("int","fp"):
        argv=["./cbp",f"sample_traces/{trace}/sample_{trace}_trace.gz"]
        run=subprocess.run(argv,capture_output=True,cwd=work,check=True)
        original=gzip.decompress((args.builds/f"{arm}.{trace}.stdout.gz").read_bytes())
        assert original==run.stdout,"observer changed upstream stdout"
        by_arm[arm,trace]=run.stderr.decode().splitlines()
        (out/f"{arm}.{trace}.events.gz").write_bytes(gzip.compress(run.stderr,mtime=0))
        print(json.dumps({"arm":arm,"trace":trace,"argv":argv,"binary_sha256":hashlib.sha256((work/"cbp").read_bytes()).hexdigest(),"stdout_matches":True}))
for trace in ("int","fp"):
    def branches(arm):
        return {int(parts[1]):parts[2:] for row in by_arm[arm,trace] if (parts:=row.split())[0]=="MISP" and parts[3]=="1"}
    left, right=branches("clean"),branches("corrected")
    keys_equal=left.keys()==right.keys()
    diffs=[dict(seq=seq,original=left.get(seq),corrected=right.get(seq))
        for seq in sorted(left.keys() | right.keys())
        if seq not in left or seq not in right or left[seq][-1]!=right[seq][-1]]
    print(json.dumps(dict(trace=trace,conditional_miss_sets_match=keys_equal,penalty_changes=diffs)))
