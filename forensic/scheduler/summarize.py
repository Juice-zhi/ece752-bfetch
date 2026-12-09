"""Check archived sample ledgers against clean stdout and emit paired metrics."""
import argparse
import csv
import gzip
import json
import re
import sys
from pathlib import Path

p=argparse.ArgumentParser(description=__doc__)
p.add_argument("evidence",type=Path)
args=p.parse_args()
def read(folder,name):
    return gzip.decompress((args.evidence/folder/name).read_bytes()).decode()
def row(folder,key,label):
    stdout=read(folder,key+".stdout.gz")
    stderr=read(folder,key+".stderr.gz")
    matches=re.findall(r"^\s*\d+\s+\d+\s+[\d.]+\s+\d+\s+\d+[^\n]*%[^\n]*",stdout,re.M)
    values=matches[-1].split()
    summaries={}
    for line in stderr.splitlines():
        if line.startswith("SUMMARY "):
            stats=dict(pair.split("=") for pair in line.split()[1:])
            summaries[stats["width"]]=stats
    issues=re.search(r"^Prefetches issued :(\d+)$",stdout,re.M)
    return [label,int(values[0]),int(values[1]),int(values[4]),int(values[9]),values[11],
            int(issues.group(1)) if issues else "",*[
                summaries[width][k] if width in summaries else ""
                for width in ("8","16") for k in ("max_depth","capacity_disagreements","overbooked_grants")]]
out=csv.writer(sys.stdout,lineterminator="\n")
out.writerow(["run","instructions","cycles","cond_misses","CycWP","CycWPPKI","bfetch_issues",
              "LDST_depth","LDST_capacity_disagreements","LDST_overwidth","ALU_depth","ALU_capacity_disagreements","ALU_overwidth"])
for trace in ("int","fp"):
    for arm,seen in [("clean","observed"),("corrected","corrected-observed")]:
        assert read("upstream",f"{arm}.{trace}.stdout.gz")==read("upstream",f"{seen}.{trace}.stdout.gz")
        out.writerow(row("upstream",f"{seen}.{trace}",f"upstream-{arm}-{trace}"))
for r in json.loads((args.evidence/"project/manifest.json").read_text()):
    key=r["variant"]+"-"+r["case"]
    out.writerow(row("project",key,key))
