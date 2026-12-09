"""Apply the official training parser to both store policies and both short windows."""
import csv
import gzip
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
work,out=[Path(k).resolve() for k in sys.argv[1:]]
src=work/'store-switch'
data={}
for window in ('default','exact-half'):
    for label in ('exec','retire'):
        folder=work/f'parsed-{window}-{label}'
        folder.mkdir()
        for group,epoch in [('int',498650),('fp',498870)]:
            trace=f'sample_traces/{group}/sample_{group}_trace.gz'
            if window=='default':
                stdout=gzip.decompress((out/f'store-{label}-{group}.stdout.gz').read_bytes())
            else:
                env=os.environ.copy()
                env.pop('STORE_RETIRE_DIAGNOSTIC',None)
                if label=='retire': env['STORE_RETIRE_DIAGNOSTIC']='1'
                p=subprocess.run([src/'cbp','-E',str(epoch),trace],cwd=src,env=env,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,check=True)
                stdout=p.stdout
                (out/f'store-half-{label}-{group}.stdout.gz').write_bytes(gzip.compress(stdout,mtime=0))
            (folder/group).mkdir()
            (folder/group/f'sample_{group}_trace.log').write_bytes(stdout)
        parser=src/'scripts/trace_exec_training_list.py'
        proc=subprocess.run([sys.executable,parser,'--trace_dir',src/'sample_traces','--results_dir',folder],capture_output=True,check=True)
        table=(folder/'results.csv').read_text()
        rows=list(csv.DictReader(table.splitlines()))
        assert len(rows)==2
        data[window+'-'+label]=dict(rows=[{key:r[key] for key in ('Workload','50PercInstr','50PercMispBr','50PercMPKI','50PercCycWP','50PercCycWPPKI','Instr','MispBr')} for r in rows],parser_sha256=hashlib.sha256(parser.read_bytes()).hexdigest())
        print(window,label,data[window+'-'+label],flush=True)
(out/'store-scoring.json').write_text(json.dumps(data,indent=2)+'\n')
