"""Run a fully ASan/UBSan-instrumented build on a complete enabled INT oracle case."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

binary, outfile = map(Path,sys.argv[1:])
trace = Path("cbp2025/sample_traces/int/sample_int_trace.gz")
argv = [str(binary.resolve()), "-b", "-N", "-B", "oracle", "-K",
        "brtc=4096,mht=2048,width=4,probe=64", str(trace)]
env = dict(ASAN_OPTIONS="detect_leaks=0", UBSAN_OPTIONS="print_stacktrace=1")
p = subprocess.run(argv, env={**os.environ, **env}, capture_output=True, text=True)
out = dict(source="2e66acc75fe64261ed25cd164c0432658b31a84f",
           opt="-O1 -g1 -fsanitize=address,undefined -fno-omit-frame-pointer",
           binary_sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),
           trace_sha256=hashlib.sha256(trace.read_bytes()).hexdigest(),
           argv=argv, env=env, stdout=p.stdout, stderr=p.stderr, exit_code=p.returncode)
with outfile.open("xb") as f:
    f.write(gzip.compress(json.dumps(out).encode(),mtime=0))
print("exit",p.returncode,"complete", "instructions = 997301\n" in p.stdout)
for s in p.stderr.splitlines():
    if "runtime error:" in s or "AddressSanitizer:" in s:
        print(s)
for s in p.stdout.splitlines():
    if s.startswith(("cycles       ", "CycWP ", "Retry issued ", "Retry useful ", "Retry recovered PCs :")):
        print(s)
