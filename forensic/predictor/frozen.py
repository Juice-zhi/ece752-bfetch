"""Run x86-64 Linux frozen binaries in fresh processes, hash files and retain complete reports."""
import gzip
import hashlib
import json
import os
import subprocess as sp
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root / "scripts"))
from parse_logs import parse

scratch = Path(sys.argv[1]).resolve()
scratch.mkdir(parents=True, exist_ok=True)
fp = root / "cbp2025/sample_traces/fp/sample_fp_trace.gz"
preload = scratch / "alloc.so"
sp.run(["g++", "-shared", "-fPIC", "-O2", root / "audit/predictors/allocation_fill.cc", "-o", preload], check=True)
def hashfile(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

records = []
for version in range(1, 6):
    binary = root / f"bin/cbp_runlts_v{version}"
    for mode in (["off"] if version < 5 else ["off", "core-W20"]):
        for fill in ["00", "01", "offset17"]:
            env = dict(os.environ, LD_PRELOAD=str(preload), AUDIT_FILL="0" if fill == "00" else "1")
            if fill == "offset17":
                env.update(AUDIT_OFFSET="17", AUDIT_LENGTH="1")
            args = [str(binary), "-b", "-N"]
            if mode == "core-W20":
                args.extend(["-B","core","-K","brtc=4096,mht=2048,width=4,probe=64","-W","20"])
            args.append(str(fp))
            result = sp.run(args, env=env, capture_output=True, text=True, check=True)
            metrics = parse(result.stdout)
            keys = ["instructions", "cycles", "cond_misp", "bf_issued"]
            record = dict(version=version, mode=mode, fill=fill, sha256=hashfile(binary), trace_sha256=hashfile(fp),
                          args=args, exit=result.returncode, stderr=result.stderr, stdout=result.stdout,
                          measurements={k:metrics.get(k) for k in keys})
            records.append(record)
            print(version,mode,fill,record['measurements'],result.stderr.splitlines()[-1],flush=True)
(scratch/"frozen.json.gz").write_bytes(gzip.compress(json.dumps(records).encode(), mtime=0))
