"""Compare clean historical reports without relying on the project's parser."""
import csv
import gzip
import hashlib
import json
from pathlib import Path
import re
import sys

builds=json.loads(gzip.decompress(Path(sys.argv[1]).read_bytes()))["builds"]
writer=csv.writer(sys.stdout,delimiter="\t",lineterminator="\n")
writer.writerow(("revision","binary_sha256","input","options","instructions","cycles","report_sha256"))
def value(text,name):
    return int(re.search(r"^"+name+r"\s*=\s*(\d+)\s*$",text,re.M).group(1))
for name in ("upstream","import","baseline","implementation"):
    build=builds[name]
    for run in build["runs"]:
        report=run["stdout"]
        writer.writerow((build["revision"],build["elf_sha256"],run["argv"][-1]," ".join(run["argv"][1:-1]),value(report,"instructions"),value(report,"cycles"),hashlib.sha256(report.encode()).hexdigest()))
    for run in build.get("cli",[]):
        assert run["rc"]==0
    if "cli" in build:
        by_knob={run["argv"][-2].partition("width=4,")[2]:run["stdout"] for run in build["cli"]}
        assert by_knob["probe=64,filterinit=2junk"]==by_knob["probe=64,filterinit=2"]
        assert "Unknown B-Fetch knob" in by_knob["proeb=64"] and "instructions =" not in by_knob["proeb=64"]
        if name=="baseline":
            assert by_knob["probe=4294967297"]==by_knob["probe=1"]
        else:
            assert "Retry eligible :0\n" in by_knob["probe=4294967297"]
            assert "Retry eligible :356699\n" in by_knob["probe=1"]
assert builds["import"]["runs"]==builds["baseline"]["runs"]
assert builds["import"]["elf_sha256"]==builds["baseline"]["elf_sha256"]
for original,enhanced in zip(builds["baseline"]["runs"],builds["implementation"]["runs"]):
    legacy="".join(s for s in enhanced["stdout"].splitlines(True) if not s.startswith("Retry "))
    assert original["stdout"]==legacy
