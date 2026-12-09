"""Join RF-writer, per-byte SQ-writer and lane-offer witnesses for each branch."""
from pathlib import Path
import gzip
import json
import sys
from collections import defaultdict

if len(sys.argv)!=3:raise SystemExit("causal_paths.py SLICE_LOG_DIR ORIGINS_LOG_DIR")
slices,origins=map(Path,sys.argv[1:])
for trace,target in (("int",8761),("fp",2406)):
    states={}
    offers={}
    sq={}
    load_outcomes={}
    for arm in ("clean","corrected"):
        stream=gzip.open(slices/f"{arm}.{trace}.edges.gz","rt")
        states[arm]={}
        for row in stream:
            _,q,pc,kind,f,r,*rest=row.split()
            regs=[tuple(map(int,v.split("/"))) for v in rest[:3] if v!="-"]
            states[arm][int(q)]=(pc,kind,int(f),int(r),int(rest[3]),int(rest[4]),regs)
        stream.close()
        offers[arm]=defaultdict(list)
        sq[arm]=defaultdict(set)
        load_outcomes[arm]={}
        with gzip.open(origins/f"{arm}.{trace}.origins.gz","rt") as stream:
            for row in stream:
                items=row.split()
                if items[0]=="LANE":
                    offers[arm][int(items[1])].append(row.strip())
                if items[0]=="LOAD":
                    load_outcomes[arm][int(items[1])] = tuple(map(int,items[3:]))
                if items[0]=="SQBYTE":
                    sq[arm][int(items[1])].add((int(items[3]),int(items[4])))
    nodes={}
    pending=[target]
    while pending:
        seq=pending.pop()
        if seq in nodes: continue
        a,b=(states[arm][seq] for arm in ("clean","corrected"))
        pa,pb=a[3:6],b[3:6]
        parents=[]
        # When every byte forwards and the SQ producer finishes strictly
        # after the local search in both runs, changing the load's issue
        # timestamp does not determine its completion in this comparison.
        def forwarded_later(arm):
            load=load_outcomes[arm].get(seq)
            if not load: return False
            agen,cache_avail,completion,any_sq_miss=load
            return not any_sq_miss and completion > agen+1
        local_limited = not (forwarded_later("clean") and forwarded_later("corrected"))
        if a[3]!=b[3] and local_limited:
            for (reg,w,ta),(r2,w2,tb) in zip(a[6],b[6]):
                assert (reg,w)==(r2,w2)
                if w and ta!=tb and (ta==a[3] or tb==b[3]):
                    parents.append((w-1,f"RF[{reg}]"))
        # Completion can be determined by a producer in the byte store queue
        # even if all architectural-register waits are unchanged.
        if a[1]=="loadOp" and a[5]!=b[5]:
            sa={seq:ready for seq,ready in sq["clean"][seq]}
            sb={seq:ready for seq,ready in sq["corrected"][seq]}
            for w in sa.keys() & sb.keys():
                if sa[w]==a[5] and sb[w]==b[5]:
                    parents.append((w,"SQ"))
        nodes[seq]=dict(pc=a[0],kind=a[1],original=list(pa),corrected=list(pb),parents=parents)
        if not parents:
            nodes[seq]["offers_original"]=offers["clean"].get(seq,[])
            nodes[seq]["offers_corrected"]=offers["corrected"].get(seq,[])
        pending.extend(p[0] for p in parents)
    print(json.dumps(dict(trace=trace,branch=target,nodes=nodes)))
