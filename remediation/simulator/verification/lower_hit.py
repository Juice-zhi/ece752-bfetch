"""Trace why the compact p64 case changes runtime with zero useful L1 retries."""
import argparse
import gzip
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from trace_pairs import GENERATE, cases, digest, read


def observe(binary, reports, outfile):
    binary = binary.resolve()
    meta, expected = read(reports)
    assert digest(binary.read_bytes()) == meta["build"]["binary_sha256"]
    raw = []
    by_period = {}
    with tempfile.TemporaryDirectory() as folder:
        trace = Path(folder) / "compact.gz"
        subprocess.run([sys.executable, GENERATE, trace, "--compact"], check=True)
        assert digest(trace.read_bytes()) == meta["inputs"]["compact"]["gzip_sha256"]
        for period in (0, 64):
            key = ("compact", "loop", period)
            flags = next(f for t, mode, n, f in cases() if (t,mode,n) == key)
            argv = [*flags, str(trace)]
            p = subprocess.run([binary,*argv], capture_output=True, text=True,
                               env={**os.environ, "SIM_CACHE_LOG":"1"}, check=True)
            assert p.stdout == expected[key]
            events = [l.split() for l in p.stderr.splitlines()]
            assert all(len(e) == 15 and e[0] == "C" for e in events)
            # Level 1 names the LLC in this event format. Only data loads count.
            by_period[period] = [e for e in events if e[3]=="1" and e[5]=="LOAD" and e[1] in ("HIT","ALLOC","MERGE")]
            raw.append(dict(period=period, argv=argv, exit_code=p.returncode, stdout=p.stdout, events=p.stderr))
    before, after = by_period[0], by_period[64]
    assert [r[7] for r in before] == [r[7] for r in after]
    diffs = [(a,b) for a,b in zip(before,after) if a[1] != b[1]]
    assert len(diffs) == 1
    old, new = diffs[0]
    assert (old[1], new[1], new[10]) == ("ALLOC", "HIT", "BF")
    assert new[13] == "1", "LLC hit must carry the retry's original ownership"
    outfile.write_bytes(gzip.compress(json.dumps(dict(revision=meta["revision"], binary_sha256=meta["build"]["binary_sha256"],
        trace_sha256=meta["inputs"]["compact"]["gzip_sha256"], p0_lookup=old, p64_lookup=new, rows=raw)).encode(),mtime=0))
    print("Single LLC demand classification changes", old, new)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("binary", type=Path)
    cli.add_argument("reports", type=Path)
    cli.add_argument("outfile", type=Path)
    args = cli.parse_args()
    if not __debug__: cli.error("Python assertions are required")
    observe(args.binary, args.reports, args.outfile)
