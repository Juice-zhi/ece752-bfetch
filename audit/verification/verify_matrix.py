"""Verify fresh logs themselves, then match immutable archived reports byte-for-byte."""
import gzip
import hashlib
import json
from pathlib import Path
import re
import sys

root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root / "scripts"))
import check_retry_traces as stock

arch = root / "results/retry_sample"
local = Path(__file__).resolve().parent
manifest = json.loads((arch / "build.json").read_text())

def records(path):
    with gzip.open(path,"rt") as f:
        meta = json.loads(next(f))
        rows = [json.loads(s) for s in f]
    return meta, rows

def inspect(path, reference, repeats):
    meta, rows = records(path)
    expected_sha = (manifest["independently_rebuilt_reference_sha256"] if reference
                    else manifest["revised_elf_sha256"])
    assert meta["binary_sha256"] == expected_sha and meta["family"] == "tage"
    assert len(meta["trace_sha256"]) == 2
    for p, h in meta["trace_sha256"].items():
        assert hashlib.sha256((root / p).read_bytes()).hexdigest() == h
    # Enumerate the preregistered configurations independently of the collector.
    cases = {(t, m, n, 0) for t in ("fp","int") for m in ("oracle","tournament","core")
             for n in (0,64)}
    cases.update({("int","oracle",None,0),("fp","tournament",7,0),
                  ("int","oracle",0,20),("int","oracle",64,20)})
    seen = {}
    for r in rows:
        case = tuple(r["case"])
        key = (case, r["repeat"])
        assert key not in seen and case in cases
        t, mode, period, bw = case
        knobs = "brtc=4096,mht=2048,width=4" + ("" if period is None else f",probe={period}")
        args = ["-b", "-N", "-B", mode, "-K", knobs]
        if bw: args.extend(["-W",str(bw)])
        args.append(f"cbp2025/sample_traces/{t}/sample_{t}_trace.gz")
        assert r["argv"][1:] == args and r["argv"][0] == meta["binary"]
        s = r["stdout"]
        assert r["exit_code"] == 0 and r["stderr"] == ""
        count = 997741 if t == "fp" else 997301
        assert s.splitlines().count("EOF") == 1 and s.splitlines().count(f"instructions = {count}") == 1
        assert re.findall(r"^BFETCH_PROBE_PERIOD = (\d+)$",s,re.M) == [str(period or 0)]
        assert len(re.findall(r"^cycles\s+= \d+$",s,re.M)) == 1
        if not reference:
            stock.check_counters(r)
            assert len(re.findall(r"^Retry [^:\n]+ :\d+$",s,re.M)) == 21
        seen[key] = s
    assert set(seen) == {(c,i) for c in cases for i in range(1, repeats+1)}
    return seen

ref = inspect(local / "ref.jsonl.gz", True, 1)
rev = inspect(local / "revised.jsonl.gz", False, 2)
for (case, repeat), stdout in rev.items():
    assert stdout == rev[(case,1)]
    legacy = "".join(s for s in stdout.splitlines(True) if not s.startswith("Retry "))
    assert legacy == ref[(case,1)]
assert rev == inspect(arch / "native-revised.jsonl.gz", False, 2)
assert ref == inspect(arch / "native-reference.jsonl.gz", True, 1)
print("Fresh/archived stdout and stderr agree for every record. Two ELF and two trace hashes verified.")
print("16 fresh baseline and 32 fresh revised runs: args, exit, EOF, counts, matrix completeness, conservation PASS")
print("trace mode period W cycles eligible issued useful unused redundant recovered later")
for (case, repeat), s in rev.items():
    if repeat != 1 or not case[2]: continue
    p = stock.parse(s)
    keys = ["cycles","retry_eligible","retry_issued","retry_useful","retry_unused_evictions",
            "retry_l1_redundant","retry_recovered_pcs","retry_recovered_pcs_later_allowed"]
    print(*case,*(p[k] for k in keys))
