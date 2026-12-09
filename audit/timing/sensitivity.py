"""Use a clean scratch build of defer.patch. Write new evidence into an empty output directory."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from replay import replay

binary, directory = map(Path, sys.argv[1:])
binary = binary.resolve()
directory.mkdir(parents=True, exist_ok=True)
trace = "cbp2025/sample_traces/int/sample_int_trace.gz"
binary_sha = hashlib.sha256(binary.read_bytes()).hexdigest()
raw = [{"binary_sha256": binary_sha, "trace_sha256": hashlib.sha256(Path(trace).read_bytes()).hexdigest(),
        "patch_sha256": hashlib.sha256(Path("audit/timing/defer.patch").read_bytes()).hexdigest(),
        "policy": "BFETCH_AUDIT_DEFER=1 enables the delayed callback; BFETCH_AUDIT_OBSERVE=1 logs stock ordering."}]
reports = {}
with gzip.open("results/retry_sample/native-revised.jsonl.gz", "rt") as f:
    next(f)
    for line in f:
        r = json.loads(line)
        if r["repeat"] == 1:
            reports[tuple(r["case"])] = r["stdout"]
replays = {}
with tempfile.TemporaryDirectory() as scratch:
    for mode in ("core", "oracle"):
        for period in (0, 64):
            for deferred in (False, True):
                argv = [str(binary), "-b", "-N", "-B", mode, "-K",
                        f"brtc=4096,mht=2048,width=4,probe={period}", trace]
                env = os.environ.copy()
                for key in ("BFETCH_AUDIT_DEFER","BFETCH_AUDIT_OBSERVE"):
                    env.pop(key, None)
                key = "BFETCH_AUDIT_DEFER" if deferred else "BFETCH_AUDIT_OBSERVE"
                env[key] = "1"
                assert binary_sha == hashlib.sha256(binary.read_bytes()).hexdigest()
                event_path = Path(scratch) / "events"
                with event_path.open("w") as events:
                    p = subprocess.run(argv, env=env, stdout=subprocess.PIPE, stderr=events,
                                       text=True, check=True)
                assert "instructions = 997301\n" in p.stdout
                if not deferred:
                    assert p.stdout == reports["int",mode,period,0]
                    replays[f"int-{mode}-{period}"] = replay(event_path)
                else:
                    assert not event_path.stat().st_size
                raw.append(dict(mode=mode, period=period, deferred=deferred, argv=argv,
                                env={key:"1"}, stdout=p.stdout, exit_code=p.returncode))
                print(mode, period, key, "complete", flush=True)
for name, record in [("sensitivity.json.gz", raw), ("replay.json", replays)]:
    b = (json.dumps(record, indent=2) + "\n").encode()
    with (directory / name).open("xb") as f:
        f.write(gzip.compress(b, mtime=0) if name.endswith(".gz") else b)
