"""Repeat both timestamps in the same ELF; test perfect D-cache as a bypass control."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
work,out=[Path(k).resolve() for k in sys.argv[1:]]
src=work/'store-switch'
shutil.copytree(work/'store-exec',src)
p=src/'lib/uarchsim.cc'
s=p.read_text()
old='data_cache_cycle = L1.access(exec_cycle, true, inst->addr);'
assert s.count(old)==1
p.write_text(s.replace(old,'''static const bool use_retire = std::getenv("STORE_RETIRE_DIAGNOSTIC") != nullptr;
            data_cache_cycle = L1.access(use_retire ? retire_stamp : exec_cycle, true, inst->addr);'''))
with (work/'store-switch.build').open('w') as f:
    for target in ('clean','cbp'):
        subprocess.run(['make','-j2',target],cwd=src,stdout=f,stderr=subprocess.STDOUT,check=True)
def sha(data):
    return hashlib.sha256(data).hexdigest()
report={}
for group in ('int','fp'):
    for perfect in (False,True):
        results={}
        for label in ('exec','retire'):
            env=os.environ.copy()
            env.pop('STORE_RETIRE_DIAGNOSTIC',None)
            if label=='retire': env['STORE_RETIRE_DIAGNOSTIC']='1'
            args=['-d'] if perfect else []
            trace=f'sample_traces/{group}/sample_{group}_trace.gz'
            proc=subprocess.run([src/'cbp',*args,trace],cwd=src,env=env,capture_output=True,check=True)
            if not perfect:
                assert proc.stdout==gzip.decompress((out/f'store-{label}-{group}.stdout.gz').read_bytes())
            else:
                assert not proc.stderr
            results[label]=sha(proc.stdout)
            report[f'{group}-{label}-perfect{int(perfect)}']=dict(argv=args+[trace],
               binary_sha256=sha((src/'cbp').read_bytes()),stdout_sha256=sha(proc.stdout),
               stderr_sha256=sha(proc.stderr),only_environment_change=(label=='retire'))
        assert (results['exec']==results['retire'])==perfect
        print(group,perfect,results,flush=True)
(out/'store-control.json').write_text(json.dumps(report,indent=2)+'\n')
