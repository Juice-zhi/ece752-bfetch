"""Matched integration comparison at default architectural resources."""
import gzip, hashlib, json, re, subprocess, sys
from pathlib import Path
build,out=[Path(p).resolve() for p in sys.argv[1:]]
root=Path(__file__).resolve().parents[2]
def sha(data): return hashlib.sha256(data).hexdigest()
report={}
for group in ('int','fp'):
    trace=f'cbp2025/sample_traces/{group}/sample_{group}_trace.gz'
    for label,extra in [('off',[]),('on',['-B','tournament'])]:
        argv=['-P',*extra,trace]
        binary=build/'project-consumer/cbp2025/cbp'
        stock=build/'project-clean/cbp2025/cbp'
        obs=subprocess.run([binary,*argv],cwd=root,capture_output=True,check=True)
        clean=subprocess.run([stock,*argv],cwd=root,capture_output=True,check=True)
        assert obs.stdout==clean.stdout and b'STRIDE Prefetcher = 1' in clean.stdout
        events=obs.stderr.splitlines()
        report[group+'-'+label]=dict(argv=argv,trace_sha256=sha((root/trace).read_bytes()),binary_sha256=sha(binary.read_bytes()),clean_sha256=sha(stock.read_bytes()),
          stdout_equal=True,events_sha256=sha(obs.stderr),hits_before_allocation=sum(r.startswith(b'A H ') for r in events),
          callbacks_before_access=sum(r.startswith(b'A F ') and int(r.split()[2])>int(r.split()[3]) for r in events),
          callbacks=sum(r.startswith(b'A F ') for r in events),
          cycles=int(re.search(rb'^cycles\s*= (\d+)',obs.stdout,re.M)[1]))
        (out/f'exposure-{group}-{label}.stdout.gz').write_bytes(gzip.compress(obs.stdout,mtime=0))
        print(group,label,report[group+'-'+label],flush=True)
(out/'exposure.json').write_text(json.dumps(report,indent=2)+'\n')
