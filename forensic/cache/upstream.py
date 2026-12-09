"""Measure L1 host-order violations at stock options. Replay just tag operations."""
import gzip
import hashlib
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

build, output = map(lambda p: Path(p).resolve(), sys.argv[1:])
output.mkdir(exist_ok=True, parents=True)
def sha(value):
    return hashlib.sha256(value).hexdigest()

def replay(rows, order, verify):
    # MRU at index zero, insertion into an empty way until the eight ways fill.
    sets = [[] for _ in range(256)]
    first = {}
    counts = Counter()
    result = bytearray(len(rows))
    samples = []
    for serial in order:
        cycle, addr, prefetch, hit, ready = rows[serial]
        block = addr // 64
        ways = sets[block % 256]
        present = block in ways
        result[serial] = present
        if verify:
            assert present == bool(hit)
        if present:
            origin = first[block]
            prior, _, prior_pf, _, prior_ready = rows[origin]
            if prior > cycle:
                counts["hit_before_install"] += 1
                counts[f"hit_before_install_pf{prefetch}_originpf{prior_pf}"] += 1
                if len(samples) < 4:
                    samples.append(dict(host_serial=serial, allocation_serial=origin, lookup=rows[serial], allocation=rows[origin]))
            if prior <= cycle < prior_ready-3:
                counts["pending_at_lookup_completion_after_request"] += 1
            ways.remove(block)
        else:
            if len(ways)==8:
                evicted=ways.pop()
                if rows[first[evicted]][0] > cycle:
                    counts["victim_before_install"] += 1
                del first[evicted]
            first[block]=serial
        ways.insert(0,block)
    return result, counts, samples

report={}
for group in ("int","fp"):
    args=[f"sample_traces/{group}/sample_{group}_trace.gz"]
    with (build / f"{group}.l1").open("wb") as raw:
        observed=subprocess.run([build/"up-log/cbp",*args], cwd=build/"up-clean", stdout=subprocess.PIPE, stderr=raw, check=True)
    stock=subprocess.run([build/"up-clean/cbp",*args], cwd=build/"up-clean", capture_output=True, check=True)
    assert observed.stdout == stock.stdout and not stock.stderr
    (output / f"up-{group}.stdout.gz").write_bytes(gzip.compress(stock.stdout,mtime=0))
    raw=(build/f"{group}.l1").read_bytes()
    def values(line):
        label,*nums=line.split()
        assert label == b"L1" and len(nums)==5
        return tuple(map(int,nums))
    rows=[values(line) for line in raw.splitlines()]
    actual,counts,samples=replay(rows,range(len(rows)),True)
    sorted_hits,_,_=replay(rows,sorted(range(len(rows)), key=lambda i:rows[i][0]),False)
    changes=Counter()
    for i,(before,after) in enumerate(zip(actual,sorted_hits)):
        if before!=after:
            changes[f'pf{rows[i][2]}_hosthit{before}_sortedhit{after}']+=1
    assert counts["hit_before_install"] > 0 and changes
    report[group]=dict(argv=args,clean_observer_stdout_equal=True,
        input_sha256=sha((build/"up-clean"/args[0]).read_bytes()),
        stdout_sha256=sha(stock.stdout),ordered_event_sha256=sha(raw),
        format="host serial is zero-based; row = [request cycle,address,prefetch,tag hit,returned available cycle]",
        events=len(rows),host_order_counts=counts,excerpts=samples,stable_sorted_hit_differences=changes,
        clean_binary=sha((build/"up-clean/cbp").read_bytes()),observer_binary=sha((build/"up-log/cbp").read_bytes()))
    print(group, counts, changes, samples[:1], flush=True)
(output/"upstream.json").write_text(json.dumps(report,indent=2)+"\n")
