"""Positive failure controls. Run only on an ELF built from 0449ce4."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from shared import chain

exe = Path(sys.argv[1]).resolve()
rows = []
with tempfile.TemporaryDirectory() as tmp:
    trace = Path(tmp) / "input.gz"
    for case in ((1, 65), (65, 1), (65, 65, 1)):
        trace.write_bytes(chain(case))
        for perturb in (0, 85, 170):
            args = ["-N", "-b", "-F", "16,16,0,0,0"]
            r = subprocess.run([exe, *args, trace], check=True, capture_output=True, text=True,
                               env={**os.environ, "MALLOC_PERTURB_":str(perturb)})
            cycles = int(re.search(r"^cycles\s+= (\d+)", r.stdout, re.M)[1])
            wpc = int(re.search(r"^CycWP\s+= (\d+)", r.stdout, re.M)[1])
            print(case, "MALLOC_PERTURB_", perturb, "cycles", cycles, "CycWP", wpc)
            assert cycles == (138 if case[0] == 1 else 15)
            rows.append(dict(sha256=hashlib.sha256(exe.read_bytes()).hexdigest(), argv=["cbp", *args, "input.gz"],
                             sources=case, perturb=perturb, trace_sha256=hashlib.sha256(trace.read_bytes()).hexdigest(),
                             stdout=r.stdout, stderr=r.stderr, exit=r.returncode, wrong_path=wpc))
assert any(r["wrong_path"] != 0 for r in rows), "requires glibc malloc perturbation"
if len(sys.argv) > 2:
    Path(sys.argv[2]).write_bytes(gzip.compress(json.dumps(rows).encode(), mtime=0))
