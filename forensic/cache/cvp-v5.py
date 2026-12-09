"""Black-box v5 archive: normal trace entry point, observation-only ELF symbol wrapper."""
import hashlib
import json
from pathlib import Path
import runpy
import struct
import subprocess
import sys
repo,build,out=[Path(p).resolve() for p in sys.argv[1:]]
rev='88ca12c6df04ce46935f4718384b6ba59135aa8a'
src='cvp1_sim_v5_noboost/'
build.mkdir()
def sha(data): return hashlib.sha256(data).hexdigest()
files={}
for name in ('cvp.h','mypredictor.cc','mypredictor.h','libcvp.a','README'):
    data=subprocess.check_output(['git','-C',repo,'show',rev+':'+src+name])
    (build/name).write_bytes(data)
    files[name]=sha(data)
assert files['libcvp.a']=='4d762b1ea663c4e7e3e6fbf7ef82ec222051f3ba7984c84e12b1ba1733864d11'
(build/'observer.cc').write_text('''#include <cstdio>
extern "C" unsigned long __real__ZN7cache_t6accessEmbm(void*,unsigned long,bool,unsigned long);
extern "C" unsigned long __wrap__ZN7cache_t6accessEmbm(void* self,unsigned long cycle,bool read,unsigned long addr) {
    const auto ready = __real__ZN7cache_t6accessEmbm(self,cycle,read,addr);
    std::fprintf(stderr, "%lu %lu %lu\\n",cycle,addr,ready);
    return ready;
}
''')
build_commands={}
for name,extra in [('clean',[]),('observe',['observer.cc','-Wl,--wrap=_ZN7cache_t6accessEmbm'])]:
    argv=['g++','-O2','-std=c++11','-no-pie','mypredictor.cc',*extra,'-L.','-lcvp','-o',name]
    subprocess.run(argv,cwd=build,check=True)
    build_commands[name]=argv
root=Path(__file__).resolve().parents[2]
inst=runpy.run_path(str(root/'audit/simulation/make-trace.py'))['instruction']
def memory(pc,kind,addr,inputs,outputs=()):
    # v5 uncompressed format: EA and byte size, immediately followed by register list.
    return inst(pc,kind,struct.pack('<QB',addr,8),inputs,outputs)
base=0x20000
mov=inst(0x1000,0,outputs=[(1,base)])
setup=mov+memory(0x1004,1,base,[1],[(3,4096)])
traces={}
for label,order in [('host',[(4096,[1,3],4),(4104,[1],5)]),('reordered',[(4104,[1],5),(4096,[1,3],4)])]:
    suffix=[memory(0x1008+4*i,1,base+offset,regs,[(dst,0)]) for i,(offset,regs,dst) in enumerate(order)]
    traces[label]=setup+b''.join(suffix)
traces['store']=mov+inst(0x1004,0,outputs=[(2,7)])+memory(0x1008,1,base,[1],[(3,4104)])+memory(0x100c,2,base+4096,[1,2])+memory(0x1010,1,base+4104,[1,3],[(4,0)])
results={}
for name,data in traces.items():
    trace=name+'.trace'
    (build/trace).write_bytes(data)
    stock=subprocess.run([build/'clean',trace],cwd=build,capture_output=True,check=True)
    logged=subprocess.run([build/'observe',trace],cwd=build,capture_output=True,check=True)
    assert stock.stdout==logged.stdout and not stock.stderr
    rows=[[int(x) for x in s.split()] for s in logged.stderr.splitlines()]
    assert rows=={'host':[[2,131072,226],[227,135168,451],[2,135176,451]],
        'reordered':[[2,131072,226],[2,135176,226],[227,135168,229]],
        'store':[[2,131072,226],[2,135168,226],[227,135176,229]]}[name]
    results[name]=dict(trace_sha256=sha(data),raw_cache_calls=logged.stderr.decode(),stdout=stock.stdout.decode())
report=dict(mirror='https://github.com/rileytuttle/valuePrediction',revision=rev,source_sha256=files,
    compiler=subprocess.check_output(['g++','--version'],text=True).splitlines()[0],
    build_commands=build_commands,binaries={n:sha((build/n).read_bytes()) for n in build_commands},results=results)
(out/'cvp-v5.json').write_text(json.dumps(report,indent=2)+'\n')
