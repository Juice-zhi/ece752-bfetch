"""Diagnostic one-argument intervention at the documented store L1 search."""
import argparse
import gzip
import hashlib
import json
import subprocess
from pathlib import Path
p=argparse.ArgumentParser()
p.add_argument('upstream',type=Path)
p.add_argument('build',type=Path)
p.add_argument('output',type=Path)
args=p.parse_args()
up,work,out=[x.resolve() for x in vars(args).values()]
def run(*a,**k):
    return subprocess.run(a,check=True,**k)
def sha(data):
    return hashlib.sha256(data).hexdigest()
results={}
for label in ('exec','retire'):
    folder=work/('store-'+label)
    folder.mkdir()
    archive=run('git','-C',up,'archive','607496629452740887dc1b90a46834cc90dda1e0',capture_output=True).stdout
    run('tar','-x','-C',folder,input=archive)
    path=folder/'lib/uarchsim.cc'
    before=path.read_text()
    old='data_cache_cycle = L1.access(exec_cycle, true, inst->addr);'
    stamp='exec_cycle' if label=='exec' else 'retire_stamp'
    new='''{
            const uint64_t retire_stamp = MAX(exec_cycle, (window.empty() ? 0 : window.back().retire_cycle));
            fprintf(stderr, "W %lu %lu %lu %lu %lu\\n", seq_no, inst->pc, exec_cycle, retire_stamp, inst->addr);
            data_cache_cycle = L1.access(STAMP, true, inst->addr);
         }'''.replace('STAMP',stamp)
    assert before.count(old)==1
    path.write_text(before.replace(old,new))
    with (work/f'store-{label}.build').open('w') as buildlog:
        run('make','-j2','cbp',cwd=folder,stdout=buildlog,stderr=subprocess.STDOUT)
    for group in ('int','fp'):
        trace=f'sample_traces/{group}/sample_{group}_trace.gz'
        observed=run(folder/'cbp',trace,cwd=folder,capture_output=True)
        raw=observed.stderr
        entries=[list(map(int,row.split()[1:])) for row in raw.splitlines()]
        early=[row for row in entries if row[2]<row[3]]
        assert early and len(early)<len(entries)
        (out/f'store-{label}-{group}.stdout.gz').write_bytes(gzip.compress(observed.stdout,mtime=0))
        if label=='exec':
            assert observed.stdout==gzip.decompress((out/f'up-{group}.stdout.gz').read_bytes())
        results[label+'-'+group]=dict(binary_sha256=sha((folder/'cbp').read_bytes()),input=trace,
           stdout_sha256=sha(observed.stdout),stream_sha256=sha(raw),write_allocations=len(entries),
           exec_before_retire=len(early),example=early[0],format=['seq','pc','exec','retire','address'])
        print(label,group,len(entries),len(early),early[0], flush=True)
(out/'store.json').write_text(json.dumps(results,indent=2)+'\n')
