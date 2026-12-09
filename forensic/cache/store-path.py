"""Identify first downstream divergences on INT using a read-only callback observer."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
work,out=[Path(k).resolve() for k in sys.argv[1:]]
src=work/'store-path'
shutil.copytree(work/'store-switch',src,ignore=shutil.ignore_patterns('*.o','*.a','cbp'))
def insert(file,old,new):
    p=src/file
    s=p.read_text()
    assert s.count(old)==1
    p.write_text(s.replace(old,new))
insert('lib/bp.cc','      misp = (pred_taken != taken);','''      misp = (pred_taken != taken);
      fprintf(stderr, "B %lu %lu %lu %d %d\\n", seq_no, pc, pred_cycle, taken, pred_taken);''')
insert('lib/uarchsim.cc','      // Search of SQ takes 1 cycle after AGEN cycle.', '''      fprintf(stderr, "L %lu %lu %lu %lu %lu\\n", seq_no, inst->addr, exec_cycle, data_cache_cycle, inst->pc);
      // Search of SQ takes 1 cycle after AGEN cycle.''')
insert('lib/uarchsim.cc','            data_cache_cycle = L1.access(use_retire ? retire_stamp : exec_cycle, true, inst->addr);','''            data_cache_cycle = L1.access(use_retire ? retire_stamp : exec_cycle, true, inst->addr);
            fprintf(stderr, "S %lu %lu %lu %lu %lu\\n", seq_no, inst->addr, exec_cycle, data_cache_cycle, inst->pc);''')
with (work/'store-path.build').open('w') as f:
    subprocess.run(['make','-j2','cbp'],cwd=src,stdout=f,stderr=subprocess.STDOUT,check=True)
streams={}
meta={}
for label in ('exec','retire'):
    env=os.environ.copy()
    env.pop('STORE_RETIRE_DIAGNOSTIC',None)
    if label=='retire': env['STORE_RETIRE_DIAGNOSTIC']='1'
    with (work/f'path-{label}.log').open('wb') as raw:
        proc=subprocess.run([src/'cbp','sample_traces/int/sample_int_trace.gz'],cwd=src,env=env,stdout=subprocess.PIPE,stderr=raw,check=True)
    assert proc.stdout==gzip.decompress((out/f'store-{label}-int.stdout.gz').read_bytes())
    streams[label]=(work/f'path-{label}.log').open('rb')
    meta[label]=hashlib.sha256((work/f'path-{label}.log').read_bytes()).hexdigest()
examples={}
flips=0
prior=None
for one,other in zip(*streams.values(), strict=True):
    a,b=one.split(),other.split()
    assert a[:2]==b[:2]
    typ=a[0].decode()
    if typ=='W': continue
    if a!=b:
        key='first_'+typ+'_difference'
        examples.setdefault(key,[one.decode().strip(),other.decode().strip()])
        if typ=='B' and a[-1]!=b[-1]:
            flips+=1
            examples.setdefault('first_direction_flip',[one.decode().strip(),other.decode().strip()])
assert flips>0
(out/'store-path.json').write_text(json.dumps(dict(binary_sha256=hashlib.sha256((src/'cbp').read_bytes()).hexdigest(),stdout_equal_prior_arms=True,stream_sha256=meta,
      format='S or L: seq, address, exec/access, data available, PC; B: seq, PC, prediction cycle, actual taken, predicted taken',
      examples=examples,individual_direction_flips=flips),indent=2)+'\n')
