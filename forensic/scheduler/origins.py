"""Identify the load and reservation supplying each terminal branch-slice value."""
from pathlib import Path
import gzip
import hashlib
import json
import shutil
import subprocess
import sys
import os

HERE=Path(__file__).resolve().parent
if len(sys.argv)!=3:raise SystemExit("origins.py UPSTREAM_RUNS NEW_SCRATCH")
builds,out=map(Path,sys.argv[1:])
out.mkdir(parents=True,exist_ok=False)
for arm in ("clean","corrected"):
    work=out/arm
    shutil.copytree(builds/arm,work)
    subprocess.run([sys.executable,HERE/"instrument.py",work],check=True)
    obs=work/"lib/observer.h"
    s=obs.read_text()
    s=s.replace("#include <cstdio>","#include <cstdio>\n#include <cstdlib>")
    s=s.replace("    ++ledger.offers;",'''    static const bool is_fp = std::getenv("TRACE_FP");
    if (width == 8 && (is_fp ? seq <= 2406 : (seq >= 8310 && seq <= 8324))) {
        std::fprintf(stderr,"LANE %lu %lu %lu %lu %lu %lu %lu %s\\n",seq,base,depth,cycle,slot,count,occupied,site);
    }
    ++ledger.offers;''')
    obs.write_text(s)
    f=work/"lib/cache.cc"
    s=f.read_text().replace('#include "cache.h"','#include "cache.h"\n#include "observer.h"')
    assert s.count('return(avail);')==1
    s=s.replace('return(avail);','''if (lane_observer::seq <= 2406 && std::getenv("TRACE_FP"))
       std::fprintf(stderr,"CACHE %lu %lu %lx %lx %lu %lu %lu %d %d %d\\n",
                    lane_observer::seq,latency,addr,addr >> num_offset_bits,cycle,avail,
                    C[index][hit ? way : victim_way].timestamp,hit,read,pf);
   return(avail);''')
    f.write_text(s)
    f=work/"lib/uarchsim.cc"
    s=f.read_text()
    assert s.count("num_load_sqmiss += (inc_sqmiss ? 1 : 0);")==1
    s=s.replace("num_load_sqmiss += (inc_sqmiss ? 1 : 0);",'''num_load_sqmiss += (inc_sqmiss ? 1 : 0);
      if (seq_no <= 2406 && std::getenv("TRACE_FP"))
         std::fprintf(stderr,"LOAD %lu %lx %lu %lu %lu %d\\n",seq_no,inst->addr,agen_cycle,data_cache_cycle,temp_cycle,inc_sqmiss);''')
    s=s.replace("uint64_t seq_no = num_uop;", "uint64_t seq_no = num_uop;\n   static std::map<uint64_t,uint64_t> audit_store_writer;")
    assert s.count("SQ[addr].exec_cycle = exec_cycle;")==1
    s=s.replace("SQ[addr].exec_cycle = exec_cycle;", """SQ[addr].exec_cycle = exec_cycle;
         if (seq_no <= 2406 && std::getenv("TRACE_FP")) audit_store_writer[addr]=seq_no;""")
    assert s.count("temp_cycle = MAX(temp_cycle, MAX(exec_cycle, SQ[addr].exec_cycle));")==1
    s=s.replace("temp_cycle = MAX(temp_cycle, MAX(exec_cycle, SQ[addr].exec_cycle));","""temp_cycle = MAX(temp_cycle, MAX(exec_cycle, SQ[addr].exec_cycle));
            if (seq_no <= 2406 && std::getenv("TRACE_FP"))
               std::fprintf(stderr,"SQBYTE %lu %lx %lu %lu %lu\\n",seq_no,addr,audit_store_writer.at(addr),SQ[addr].exec_cycle,SQ[addr].ret_cycle);""")
    f.write_text(s)
    (work/"cbp").unlink()
    with (out/f"{arm}.build").open("wb") as log:
        subprocess.run(["make","-j2","cbp"],cwd=work,stdout=log,stderr=subprocess.STDOUT,check=True)
    for trace in ("int","fp"):
        argv=["./cbp",f"sample_traces/{trace}/sample_{trace}_trace.gz"]
        env={**os.environ,**({"TRACE_FP":"1"} if trace=="fp" else {})}
        run=subprocess.run(argv,cwd=work,env=env,capture_output=True,check=True)
        assert run.stdout==gzip.decompress((builds/f"{arm}.{trace}.stdout.gz").read_bytes())
        (out/f"{arm}.{trace}.origins.gz").write_bytes(gzip.compress(run.stderr,mtime=0))
        print(json.dumps(dict(arm=arm,trace=trace,binary_sha256=hashlib.sha256((work/"cbp").read_bytes()).hexdigest(),argv=argv,stdout_matches=True)),flush=True)
