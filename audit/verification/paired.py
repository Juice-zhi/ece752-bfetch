"""Extra INT integration cells with normal core misprediction penalties and stride toggle."""
import gzip
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

def digest(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()

ref, revised, out = sys.argv[1:]
trace = "cbp2025/sample_traces/int/sample_int_trace.gz"
data = [dict(sha256={p:digest(p) for p in [ref,revised,trace]})]
for stride in (False, True):
    for n in (0, 64):
        pair = []
        for binary in (ref, revised):
            argv = [str(Path(binary).resolve()), "-P" if stride else "-N", "-B", "core", "-K",
                    f"brtc=4096,mht=2048,width=4,probe={n}", trace]
            run = subprocess.run(argv, capture_output=True, check=True, text=True)
            assert "instructions = 997301\n" in run.stdout
            assert "PERFECT_BRANCH_PRED = 0\n" in run.stdout
            row = dict(stride=stride, period=n, argv=argv, stdout=run.stdout,
                       stderr=run.stderr, exit_code=run.returncode)
            data.append(row)
            pair.append(row)
        legacy = "".join(s for s in pair[1]["stdout"].splitlines(True) if not s.startswith("Retry "))
        assert legacy == pair[0]["stdout"] and pair[0]["stderr"] == pair[1]["stderr"]
        fields = [re.search(pattern, pair[1]["stdout"], re.M)[1] for pattern in
                  [r"^cycles\s+= (\d+)",r"^Retry eligible :(\d+)",r"^Retry issued :(\d+)",
                   r"^Retry useful :(\d+)",r"^Retry recovered PCs :(\d+)"]]
        print("stride", int(stride), "period", n, "cycles/eligible/issued/useful/recovered", *fields, flush=True)
with Path(out).open("xb") as f:
    f.write(gzip.compress(json.dumps(data).encode(), mtime=0))
