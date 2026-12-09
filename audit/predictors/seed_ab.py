"""Source intervention to measure the effect of consuming the fetch TAGE RNG in a private walk.

Usage: python3 audit/predictors/seed_ab.py NATIVE_BINARY SCRATCH_DIR
The fresh checkpoint build NATIVE_BINARY must use make's default GCC -O3 configuration.
"""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from parse_logs import parse

EVIDENCE = "2e66acc75fe64261ed25cd164c0432658b31a84f"

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("native", type=Path)
    parser.add_argument("scratch", type=Path)
    args = parser.parse_args()
    tmp = args.scratch.resolve()
    tmp.mkdir(exist_ok=False)
    subprocess.run(["git", "-C", str(ROOT), "archive", "-o", str(tmp/"src.tar"),
                    EVIDENCE, "cbp2025"], check=True)
    subprocess.run(["tar","xf","src.tar"],cwd=tmp,check=True)
    build = tmp/"cbp2025"
    header = build/"cbp2016_tage_sc_l.h"
    original = header.read_text()
    old = "HistoryUpdate (PC, brtype, taken, taken, nextPC, h);"
    new = """const auto saved = Seed;
            HistoryUpdate (PC, brtype, taken, taken, nextPC, h);
            if (saved != Seed) ++private_seed_advances;
            Seed = saved;"""
    assert original.count(old) == 1
    marker = "uint64_t Seed;"
    assert original.count(marker) == 1
    header.write_text(original.replace(old, new).replace(marker,
        "unsigned long private_seed_advances = 0;\n" + marker).replace(
        "void terminate()\n        {", 'void terminate()\n        {\n            fprintf(stderr, "private_seed_advances=%lu\\n", private_seed_advances);'))
    with (tmp/"build.log").open("w") as f:
        subprocess.run(["make","-j1","cbp"],cwd=build,check=True,stdout=f,stderr=subprocess.STDOUT)
    binaries = dict(stock=args.native.resolve(), restored=build/"cbp")
    reports = []
    for trace in ("fp","int"):
        for mode, shadow in (("oracle", 0), ("oracle", 1), ("core", 0)):
            for label, binary in binaries.items():
                cmd = [str(binary), "-b", "-N", "-B", mode, "-K",
                       f"brtc=4096,mht=2048,width=4,probe=64,shadow={shadow}",
                       f"cbp2025/sample_traces/{trace}/sample_{trace}_trace.gz"]
                run = subprocess.run(cmd, cwd=ROOT, text=True, capture_output=True, check=True)
                d = parse(run.stdout)
                print(trace,mode,shadow,label, *(d[k] for k in
                      ("instructions","cycles","cond_misp","bf_issued")),run.stderr.strip(),flush=True)
                reports.append(dict(build=label, trace=trace, mode=mode, shadow=shadow, argv=cmd,
                                    sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),
                                    stdout=run.stdout, stderr=run.stderr, exit=run.returncode))
    (tmp/"reports.json.gz").write_bytes(gzip.compress(json.dumps(reports).encode(), mtime=0))
if __name__ == "__main__":
    main()
