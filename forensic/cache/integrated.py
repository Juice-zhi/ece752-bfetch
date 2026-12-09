"""Closed loop compact trace, observer-neutrality check and timestamped replay."""
import gzip
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path
root=Path(__file__).resolve().parents[2]
build, output = map(lambda p: Path(p).resolve(), sys.argv[1:])
output.mkdir(parents=True,exist_ok=True)
trace=build/"compact.gz"
subprocess.run([sys.executable,root/"audit/simulation/make-trace.py",trace,"--compact"],check=True)
def digest(data):
    return hashlib.sha256(data).hexdigest()
def run(label,args):
    binary=build/f"project-{label}/cbp2025/cbp"
    p=subprocess.run([binary,*args],cwd=build,check=True,capture_output=True)
    return p,digest(binary.read_bytes())
def update(level,positive):
    return min(7,max(0,level+(1 if positive else -1)))
report={}
for period in (0,1,7,64):
    args=["-b","-N","-B","tournament","-L","1","-F","1,1,1,1,0","-w","16","-D","9,1,64,1,12,2,64,3,14,4,64,8,40","-K",f"probe={period}",trace.name]
    outputs={}
    for label in ("clean","log","fence"):
        p,binary=run(label,args)
        if label=="clean":
            clean_stdout=p.stdout
        elif label=="log":
            assert p.stdout==clean_stdout
            timeline=p.stderr.decode().splitlines()
            (output/f"compact-N{period}.events.gz").write_bytes(gzip.compress(p.stderr,mtime=0))
        else:
            assert not p.stderr
        (output/f"compact-{label}-N{period}.stdout.gz").write_bytes(gzip.compress(p.stdout,mtime=0))
        counters={}
        for field in ("cycles","Prefetches issued","Retry issued","Retry useful","Retry blocked to allowed"):
            counters[field]=int(re.search(rb"^"+field.encode()+rb"\s*[:=]\s*(\d+)",p.stdout,re.M)[1])
        outputs[label]=dict(binary_sha256=binary,stdout_sha256=digest(p.stdout),counters=counters)
    all_feedback=[tuple(map(int,line.split()[1:])) for line in timeline if line.startswith('FB ')]
    delivered=[]
    seen=[]
    host_level=2
    differences=[]
    for serial,line in enumerate(timeline):
        kind,*nums=line.split()
        data=list(map(int,nums))
        if kind=='FB':
            seen.append(data)
        elif kind=='DEL':
            _,pc,sign,probe=data
            event=seen.pop(0)
            assert [pc,sign,probe]==event[2:5]
            delivered.append(event)
            host_level=update(host_level,sign)
        elif kind=='GATE':
            cycle,addr,pc,*banks,allowed=data
            assert pc==0x1020 and banks==[host_level]*3 and bool(allowed)==bool(host_level)
            level=2
            for time,_,owner,sign,probe,ready in sorted(all_feedback,key=lambda f:f[0]):
                if time>cycle: break
                assert owner==pc
                level=update(level,sign)
            if bool(level)!=bool(allowed):
                differences.append(dict(serial=serial,cycle=cycle,addr=addr,host=host_level,reference=level,
                                    latest_delivered=delivered[-1]))
    assert not seen
    report[period]=dict(argv=args,input_sha256=digest(trace.read_bytes()),outputs=outputs,
                        gate_count=sum(l.startswith('GATE') for l in timeline), feedback=len(delivered),
                        differing_gates=len(differences),examples=differences[:2])
    print(period,report[period]["differing_gates"],outputs["clean"]["counters"],outputs["fence"]["counters"])
assert report[1]["differing_gates"]==58
(output/"compact.json").write_text(json.dumps(report,indent=2)+"\n")
