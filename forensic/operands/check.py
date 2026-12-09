"""Compare portable observations, excluding environment-dependent executable identities."""
import json
from pathlib import Path
import sys

raw = Path(sys.argv[1])
def load(label):
    return {v["case"]: v["cycles"] for v in map(json.loads, (raw / (label + ".jsonl")).read_text().splitlines())}
stock = dict(slow_A=138, slow_B=15, slow_C=15, add_A=42, add_B=12, madd_C=15, independent=12)
good = dict(slow_A=138, slow_B=138, slow_C=138, add_A=42, add_B=42, madd_C=138, independent=12)
for name in ("old", "upstream", "obs", "9dd961f", "1700180", "131fb62", "0449ce4"):
    assert load(name) == stock, name
for name in ("fix", "fixedobs"):
    assert load(name) == good, name
default_stock = dict(slow_A=350, slow_B=289, slow_C=289, add_A=301, add_B=286, madd_C=289, independent=286)
default_fixed = dict(slow_A=350, slow_B=350, slow_C=350, add_A=301, add_B=301, madd_C=350, independent=286)
assert load("upstream.default") == default_stock
assert load("fix.default") == default_fixed
scan = (raw / "scan.txt").read_text()
for expected in ("macros=997301 uops=1138403", "macros=997741 uops=1313295",
                 "raw_source_65=26107 first=0 store_data=26107 store_index=0 other=0",
                 "raw_source_65=5294 first=0 store_data=5294 store_index=0 other=0"):
    assert expected in scan, expected
assert scan.count("masked=0 masked_memory=0 absent_A_present_B_or_C=0") == 2
for name in ("int", "fp"):
    a, b = [raw / f"sample_{name}_trace.{arm}.txt" for arm in ("upstream", "fix")]
    assert a.read_bytes() == b.read_bytes() and a.stat().st_size > 1000, a
for name,expected in (("upstream",(101,11,11)),("fix",(101,101,101))):
    got = tuple(int(x.split("=")[-1]) for x in (raw / f"helper-{name}.txt").read_text().splitlines())
    assert got == expected, got
for orig, diag in (("upstream","obs"),("fix","fixedobs")):
    assert (raw / f"branch.{orig}.txt").read_bytes() == (raw / f"branch.{diag}.txt").read_bytes()
for name, wpc in (("upstream","12"),("fix","26")):
    row = next(l.split() for l in (raw/f"branch.{name}.txt").read_text().splitlines() if l.startswith("31 True 33 "))
    assert row[2]=="33" and row[-3]==wpc, row
print("Historical chains, counterfactual, helper, both sample reports and branch-tail controls passed.")
