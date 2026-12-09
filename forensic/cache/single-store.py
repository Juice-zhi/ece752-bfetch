"""Five legal A64-style dynamic records, only their trace-level facts are encoded."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import runpy
import struct
import subprocess
import sys
root=Path(__file__).resolve().parents[2]
build,out=[Path(p).resolve() for p in sys.argv[1:]]
inst=runpy.run_path(str(root/'audit/simulation/make-trace.py'))['instruction']
base=0x20000
results={}
for kind in ('ordered','adjacent','forward','independent'):
    records=[inst(0x1000,0,outputs=[(1,base)]),inst(0x1004,0,outputs=[(2,7)])]
    if kind!='independent':
        records.append(inst(0x1008,1,struct.pack('<QBB',base,8,0),[1],[(3,4104 if kind=='ordered' else 0)]))
    else:
        records.append(inst(0x1008,0,outputs=[(3,0)]))
    records.append(inst(0x100c,2,struct.pack('<QBBB',base+4096,8,0,0),[1,2]))
    addr=base+4096+(0 if kind=='forward' else 8)
    records.append(inst(0x1010,1,struct.pack('<QBB',addr,8,0),[1,3] if kind=='ordered' else [1],[(4,7 if kind=='forward' else 0)]))
    trace=f'one-{kind}.gz'
    encoded=gzip.compress(b''.join(records),mtime=0)
    (build/trace).write_bytes(encoded)
    outputs=[]
    for label in ('exec','retire'):
        env=os.environ.copy()
        env.pop('STORE_RETIRE_DIAGNOSTIC',None)
        if label=='retire': env['STORE_RETIRE_DIAGNOSTIC']='1'
        argv=['-F','16,16,1,1,0',trace]
        binary=build/'store-path/cbp'
        proc=subprocess.run([binary,*argv],cwd=build,env=env,check=True,capture_output=True)
        outputs.append(proc.stdout)
        results[f'{kind}-{label}']=dict(binary_sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),
                argv=argv,input_sha256=hashlib.sha256(encoded).hexdigest(),stdout=proc.stdout.decode(),events=proc.stderr.decode())
        print(kind,label,proc.stderr.decode(),flush=True)
    if kind=='independent':
        assert outputs[0]==outputs[1]
(out/'single-store.json').write_text(json.dumps(results,indent=2)+'\n')
