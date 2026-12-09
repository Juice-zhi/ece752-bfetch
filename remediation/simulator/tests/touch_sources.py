"""Replay the audit's unchanged store/SQ inputs and check first-touch versus service."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import re
import runpy
import struct
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[3]
audit = runpy.run_path(str(ROOT / "audit/cache/test_use_sources.py"))
encode = audit["instruction"]


def counts(stdout):
    values = dict(re.findall(r"^(Retry [^:\n]+)\s*:(\d+)$", stdout, re.M))
    return {key.strip(): int(value) for key, value in values.items()}


def main(binary, output):
    binary = binary.resolve()
    cases = {kind: gzip.decompress(audit["generate"](kind)) for kind in ("load", "store", "sq")}
    addr = 0x1000000 + 65 * 4096
    store = encode(0x104c, 2, struct.pack("<QBBB", addr, 8, 0, 0), (1, 7))
    following = encode(0x1050, 1, struct.pack("<QBB", addr, 8, 0), (1,), [(2, 0)])
    end = cases["store"].index(store) + len(store)
    assert cases["store"][end:end + len(following)] == following
    cases["store-eof"] = cases["store"][:end]
    cases["store-eof-plus-load"] = cases["store"][:end + len(following)]
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        for case, data in cases.items():
            path = Path(tmp) / (case + ".gz")
            path.write_bytes(gzip.compress(data, mtime=0))
            for period in (0, 64):
                argv = ["-b", "-N", "-B", "tournament", "-L", "1", "-F", "1,1,1,1,0",
                        "-w", "16", "-D", "9,1,64,1,12,2,64,3,14,4,64,8,150",
                        "-K", f"probe={period},filterinit=0,filterthr=3", path.name]
                run = subprocess.run([binary, *argv], cwd=tmp, text=True, capture_output=True, check=True)
                assert not run.stderr
                n = counts(run.stdout)
                categories = ["useful", "unused evictions", "L1 redundant", "L1 unresolved resident",
                              "L1 unresolved pending", "L1 unresolved lookup", "L1 undelivered feedback"]
                assert n["Retry issued"] == sum(n["Retry " + k] for k in categories)
                activated = int(period != 0 and case != "store-eof")
                assert n["Retry useful"] == activated
                assert n["Retry L1 first store touch"] == (activated and case != "load")
                assert n["Retry L1 first load touch"] == (activated and case == "load")
                assert n["Retry L1 first forwarded touch"] == n["Retry L1 first timely data response"] == 0
                assert n["Retry L1 first late data response"] == (activated and case == "load")
                assert n["Retry L1 unresolved pending"] == int(period != 0 and case == "store-eof")
                assert n["Retry blocked to allowed"] == activated
                if case in ("load", "sq", "store"):
                    assert n["Retry recovered PCs later allowed"] == activated
                cyc = int(re.search(r"^cycles\s*= (\d+)$", run.stdout, re.M)[1])
                rows.append(dict(case=case, argv=argv, trace_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                                 stdout=run.stdout, cycles=cyc))
                print(case, period, "cycles", cyc, "touch/data/pending", n["Retry useful"],
                      n["Retry L1 first late data response"], n["Retry L1 unresolved pending"])
        for case in ("store", "sq"):
            assert len({r["cycles"] for r in rows if r["case"] == case}) == 1
    if output:
        evidence = dict(elf_sha256=hashlib.sha256(binary.read_bytes()).hexdigest(), runs=rows)
        output.write_bytes(gzip.compress(json.dumps(evidence).encode(), mtime=0))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("binary", type=Path)
    p.add_argument("--raw", type=Path)
    args = p.parse_args()
    main(args.binary, args.raw)
