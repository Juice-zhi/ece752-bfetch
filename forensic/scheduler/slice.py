"""Record source-ready edges for mispredicted-branch critical paths on the two samples."""
from pathlib import Path
import gzip
import hashlib
import json
import shutil
import subprocess
import sys

if len(sys.argv)!=3: raise SystemExit("slice.py UPSTREAM_RUNS NEW_SCRATCH")
builds,out=map(Path,sys.argv[1:])
out.mkdir(parents=True,exist_ok=False)
all_runs={}
for arm in ("clean","corrected"):
    work=out/arm
    shutil.copytree(builds/arm,work)
    f=work/"lib/uarchsim.cc"
    s=f.read_text()
    def insert(before,addition):
        global s
        assert s.count(before)==1,before
        s=s.replace(before,addition+"\n"+before)
    insert("   // Schedule an execution lane.",'''   static uint64_t writer[RFSIZE];
   const auto audit_start = exec_cycle;
   static const uint64_t limit = std::getenv("SLICE_LIMIT") ? std::strtoul(std::getenv("SLICE_LIMIT"), nullptr, 10) : 0;
   if (seq_no <= limit) {
       fprintf(stderr,"S %lu %lx %s %lu %lu",seq_no,inst->pc,cInfo[static_cast<uint8_t>(inst->insn_class)],fetch_cycle,audit_start);
       for (const auto operand : {inst->A,inst->B,inst->C}) {
          if (operand.valid && inst->A.log_reg != RFZERO)
             fprintf(stderr," %lu/%lu/%lu",uint64_t(operand.log_reg),writer[operand.log_reg],RF[operand.log_reg]);
          else fprintf(stderr," -");
       }
   }''')
    insert("   const uint64_t agen_cycle",'''   if (seq_no <= limit) fprintf(stderr," %lu",exec_cycle);''')
    insert("   // Update destination register timestamp.",'''   if (seq_no <= limit) {
       fprintf(stderr," %lu %lu\\n",exec_cycle,inst->D.valid ? uint64_t(inst->D.log_reg) : UINT64_MAX);
       if(inst->D.valid && inst->D.log_reg != RFZERO) writer[inst->D.log_reg]=1+seq_no;
   }''')
    f.write_text(s)
    (work/"cbp").unlink()
    with (out/f"{arm}.build").open("wb") as log:
        subprocess.run(["make","-j2","cbp"],cwd=work,stdout=log,stderr=subprocess.STDOUT,check=True)
    import os
    for trace,limit in (("int",8761),("fp",2406)):
        argv=["./cbp",f"sample_traces/{trace}/sample_{trace}_trace.gz"]
        run=subprocess.run(argv,cwd=work,env={**os.environ,"SLICE_LIMIT":str(limit)},capture_output=True,check=True)
        assert run.stdout==gzip.decompress((builds/f"{arm}.{trace}.stdout.gz").read_bytes())
        (out/f"{arm}.{trace}.edges.gz").write_bytes(gzip.compress(run.stderr,mtime=0))
        records={}
        for row in run.stderr.decode().splitlines():
            _,seq,pc,kind,fetch,req,*rest=row.split()
            edges=[]
            for edge in rest[:3]:
                if edge!="-":
                    reg,writer_id,ready=map(int,edge.split("/"))
                    edges.append((reg,writer_id-1,ready))
            records[int(seq)]=dict(pc=pc,kind=kind,fetch=int(fetch),request=int(req),
                edges=edges,grant=int(rest[3]),completion=int(rest[4]),dst=int(rest[5]))
        all_runs[arm,trace]=records
        print(json.dumps(dict(arm=arm,trace=trace,limit=limit,argv=argv,
              binary_sha256=hashlib.sha256((work/"cbp").read_bytes()).hexdigest(),stdout_matches=True)))
for trace,branch in (("int",8761),("fp",2406)):
    left,right=(all_runs[arm,trace] for arm in ("clean","corrected"))
    pending=[branch]
    path={}
    while pending:
        seq=pending.pop()
        if seq in path: continue
        a,b=left[seq],right[seq]
        path[seq]={"original":a,"corrected":b}
        # On changed eligibility, follow each changed source that sets a maximum
        # in either arm. Includes ties; do not assign a unique cause to a tie.
        if a["request"]!=b["request"]:
            for (ra,wa,ta),(rb,wb,tb) in zip(a["edges"],b["edges"]):
                assert (ra,wa)==(rb,wb)
                if wa>=0 and ta!=tb and (ta==a["request"] or tb==b["request"]):
                    pending.append(wa)
    print(json.dumps(dict(trace=trace,branch=branch,critical_slice=path)))
