"""Validate the retained reports from their stdout and pairings. Run with Python assertions enabled."""
from pathlib import Path
import gzip
import json
import re
import sys

if not __debug__:
    raise RuntimeError("Enable assertions")
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parents[1]/"scripts"))
from parse_logs import parse
def records(name):
    return json.loads(gzip.decompress((here/"raw"/(name+".json.gz")).read_bytes()))
def runs(name):
    return {r["name"]:r for r in records(name)}
def readings(record):
    d=parse(record["stdout"])
    return tuple(int(d[k]) if d[k] else None for k in ("instructions","cycles","cond_misp","bf_issued"))
r=runs("reports")
for version in ("earliest","upstream-607","upstream-reset"):
    assert r[version+"-perfect"]["exit"]==-6 and "unordered_map::at" in r[version+"-perfect"]["stderr"]
for fill,count in [("0",61405),("85",12297829382473095815),("170",6148914691236578610)]:
    for mode,expected in [("upstream-607",count),("upstream-reset",61405)]:
        case=r[mode+"-default-"+fill]
        assert readings(case)==(997741,192691,1145,None)
        assert parse(case["stdout"])["cyc_wp"]==str(expected)
        assert "1.1476      61405    53.6288    61.5440" in case["stdout"]
f=records("frozen")
assert len(f)==18
for case in f:
    assert case["exit"]==0 and case["stderr"].count("audit_filled_allocations=1")==1
    if case["mode"]=="off":
        assert readings(case)==(997741,156854,1081 if case["fill"]=="00" else 1105,None)
    else:
        expected={"00":(158056,1068,22489),"01":(158137,1124,20509),"offset17":(158097,1096,21237)}
        assert readings(case)[1:]==expected[case["fill"]]
o=runs("observation")
pr=runs("project")
for trace,issued in [("int",57397),("fp",21682)]:
    stock=o[trace+"-stock"]
    assert stock["stdout"]==o[trace+"-FORENSIC_FULL_ARF"]["stdout"]
    assert "hidden_reads=0" in stock["stderr"] and readings(stock)[3]==issued
    assert stock["stdout"]==pr["revised-"+trace]["stdout"]
assert readings(o["fp-FORENSIC_RESTORE_SEED"])[1:]==(156792,1172,21688)
for sh,shared in [(0,130),(1,136)]:
    assert readings(o[f"phased-{sh}-stock"])==(14913,5022,shared,0)
    assert readings(o[f"phased-{sh}-FORENSIC_RESTORE_SEED"])==(14913,5022,130,0)
assert readings(runs("deferred")["int-deferred"])==(997301,333250,263,13333)
s=records("public-copy")
for case in s:
    assert case["size"]==12656 and case["exit"]==0
    changed=case["mode"]=="reference" and case["preconstruction_byte17"]==1
    assert readings(case)==(997741,193171 if changed else 192152,1101 if changed else 1075,None)
    assert ("1.1035      61682    56.0236    61.8217" if changed else "1.0774      60629    56.3991    60.7663") in case["stdout"]
for case in records("public-events-excerpt"):
    direction=case["env"]["AUDIT_FILL"]
    assert "call 8933 0 449d9c 9527 "+direction in case["stderr"]
for case in records("public-histories"):
    changed=case["mode"]=="observed" and case["field"]=="calls"
    assert readings(case)==(997741,192066 if changed else 192152,1068 if changed else 1075,None)
    assert 'FIRST_SC pc=8000031c' in case["stderr"]
for name in ("README.md","public-sources.md"):
    for link in re.findall(r'\]\(([^)]+)\)',(here/name).read_text()):
        if link.startswith(("http","#")): continue
        assert (here/link.split("#")[0]).is_file(),link
print("PASS upstream control and scoring fields, 18 frozen runs, observer/stock equality, private-seed paired reports, reference source reconstruction and first direction divergence")
