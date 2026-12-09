"""Recount a warm native report from the encoded INT trace and passive event stream.

The sample uses positive L1D search latency. Its L1 feedback is generated during
cache service before retirement and delivered in the later feedback phase.
"""
import argparse
import copy
from collections import Counter
import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "remediation/campaign"))
import manifest
import report

PREFETCH = (b"BF", b"STRIDE")
INVENTORY = ("retry_unlooked_up", "retry_untouched_pending", "retry_untouched_resident",
             "retry_feedback_pending")
COUNTERS = """l1_prefetch_accesses l1_prefetch_misses l3_prefetch_accesses l3_prefetch_misses
llc_read_fills memory_requests memory_read_bytes memory_wait_cycles retry_memory_requests
retry_memory_wait_cycles bfetch_issued stride_issued retry_issued retry_redundant retry_useful
retry_unused""".split() + [source+quantity for source in ("retry_", "prefetch_") for quantity in
                           ("first_load_touch","first_store_touch","first_forwarded_touch","data_timely","data_late")]


def decode_boundaries(trace, warm):
    data = gzip.decompress(trace.read_bytes())
    pos = n = uops = branches = 0
    warm_uops = None
    while pos < len(data):
        _, cls = struct.unpack_from("<QB", data, pos)
        pos += 9
        base = offset = 0
        if cls in (1, 2):
            base = data[pos+9]
            pos += 10
            if cls == 2:
                offset = data[pos]
                pos += 1
        if cls in (3, 4, 5, 9, 10, 11):
            pos += 1 + 8 * data[pos]
        inputs = data[pos]
        pos += 1 + inputs
        outputs = data[pos+1:pos+1+data[pos]]
        pos += 1 + len(outputs)
        pieces = len(outputs)
        for reg in outputs:
            pos += 8
            if 32 <= reg < 64:
                pieces += int(struct.unpack_from("<Q", data, pos)[0] != 0)
                pos += 8
        if cls == 2:
            pieces = max(1, inputs - 1 - offset) + base
        uops += max(1, pieces)
        n += 1
        if n == warm:
            warm_uops = uops
        if n > warm and cls == 3:
            branches += 1
    assert pos == len(data) and warm_uops is not None
    return n, warm_uops, uops, branches


class Ledger:
    def __init__(self):
        self.events = Counter()
        self.unlooked = self.resident = 0
        self.pending_probes = set()
        self.pending_prefetch = set()
        self.data_claimed = set()
        self.awaiting_bytes = {}
        self.feedback_cycle = -1
        self.feedback = Counter()

    def cache(self, tokens):
        _, tag, tick, level, width, source, issued, addr, pc, probe, owner, born, ownerpc, mark, service = tokens
        l1 = level == b"3" and source != b"IF"
        llc = level == b"1"
        probe, marked = probe == b"1", mark == b"1"
        access = tag in (b"ALLOC", b"MERGE", b"HIT")
        if llc:
            if tag == b"ALLOC":
                self.events["llc_read_fills"] += 1
            if access and source in PREFETCH:
                self.events["l3_prefetch_accesses"] += 1
                self.events["l3_prefetch_misses"] += tag == b"ALLOC"
            if tag == b"MEM":
                wait = int(service) - int(tick)
                self.events["memory_requests"] += 1
                self.events["memory_read_bytes"] += int(width)
                self.events["memory_wait_cycles"] += wait
                if probe:
                    self.events["retry_memory_requests"] += 1
                    self.events["retry_memory_wait_cycles"] += wait
        if not l1:
            return
        line = int(addr) // int(width)
        if source in PREFETCH:
            if tag == b"SUBMIT":
                self.events["bfetch_issued" if source == b"BF" else "stride_issued"] += 1
                self.events["retry_issued"] += probe
                self.unlooked += probe
            if access:
                self.events["l1_prefetch_accesses"] += 1
                self.events["l1_prefetch_misses"] += tag == b"ALLOC"
                self.unlooked -= probe
                if tag == b"ALLOC":
                    self.pending_prefetch.add(line)
                    if probe:
                        self.pending_probes.add(line)
                elif probe:
                    self.events["retry_redundant"] += 1
        if tag in (b"TOUCH", b"UNUSED"):
            if tag == b"TOUCH":
                kind = {b"LOAD":"first_load_touch", b"STORE":"first_store_touch",
                        b"SQ":"first_forwarded_touch"}[source]
                self.events["prefetch_"+kind] += 1
                if marked:
                    self.events["retry_"+kind] += 1
                    if line in self.pending_probes:
                        self.pending_probes.remove(line)
                    else:
                        self.resident -= 1
            elif marked:
                self.resident -= 1
            if marked:
                if self.feedback_cycle != int(tick):
                    self.feedback_cycle = int(tick)
                    self.feedback.clear()
                outcome = "retry_useful" if tag == b"TOUCH" else "retry_unused"
                self.feedback[outcome] += 1
                self.events[outcome] += 1
        if source == b"LOAD" and owner in PREFETCH and tag in (b"HIT", b"MERGE"):
            key = (line, born, ownerpc)
            if key not in self.data_claimed:
                self.data_claimed.add(key)
                if tag == b"MERGE":
                    self.awaiting_bytes[line] = marked
                else:
                    self.events["prefetch_data_timely"] += 1
                    self.events["retry_data_timely"] += marked
        if tag == b"FILL" and line in self.pending_prefetch:
            self.pending_prefetch.remove(line)
            if line in self.pending_probes:
                self.pending_probes.remove(line)
                self.resident += 1
            if line in self.awaiting_bytes:
                self.events["prefetch_data_late"] += 1
                self.events["retry_data_late"] += self.awaiting_bytes.pop(line)
        assert self.unlooked >= 0 and self.resident >= 0

    def snapshot(self, tick):
        # All outcomes generated in the current cache phase still await core delivery.
        transit = self.feedback if self.feedback_cycle == tick else {}
        cumulative = self.events.copy()
        cumulative.subtract(transit)
        inventory = dict(zip(INVENTORY, (self.unlooked, len(self.pending_probes), self.resident,
                                         sum(transit.values()))))
        return {"cycle":tick, "inventory":inventory, "cumulative":dict(cumulative)}


def compare_fields(expected, metrics):
    differences = {key: (value, metrics[key]) for key, value in expected.items() if metrics[key] != value}
    if differences:
        raise ValueError(f"event-stream mismatch: {differences}")


def negative_controls(run, parsed, observed):
    broken = copy.deepcopy(parsed)
    broken["metrics"]["retry_unresolved"] += 1
    try:
        report.parse_report(manifest.canonical(broken)+b"\n", run)
    except ValueError as error:
        bad_balance = str(error)
    else:
        raise AssertionError("validator accepted a dropped outcome")
    # Swapping one timely and late probe response can preserve every schema
    # inequality. Only comparison to the ordered lookup and fill stream tests it.
    swapped = copy.deepcopy(parsed)
    for key in ("retry_", "prefetch_"):
        swapped["metrics"][key+"data_late"] -= 1
        swapped["metrics"][key+"data_timely"] += 1
    plausible = report.parse_report(manifest.canonical(swapped)+b"\n", run)
    try:
        compare_fields(observed, plausible)
    except ValueError as error:
        bad_timing = str(error)
    else:
        raise AssertionError("event recount accepted an incorrect use classification")
    return {"lost_outcome_validator":bad_balance,"timeliness_swap_event_recount":bad_timing}


def check(build, binary):
    name = "int/sample_int_trace.gz"
    trace = ROOT / "cbp2025/sample_traces" / name
    total, size, sha = manifest.SAMPLES[name]
    warm = total // 2
    n, warm_uops, all_uops, cond = decode_boundaries(trace, warm)
    assert n == total
    request = {"prefetch":"bfetch","predictor":"oracle","retry_period":16,
               "retry_phase":5,"memory_cycles_per_block":10,"warmup":"half"}
    run = manifest._run(build, {"name":name,"instructions":total,"sha256":sha,"bytes":size},
                        request,"validation")
    manifest.validate_run(run)
    ledger = Ledger()
    rows = retired = 0
    snapshots = {}
    digest = hashlib.sha256()
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        shutil.copyfile(binary, d/"simulator")
        (d/"simulator").chmod(0o500)
        shutil.copyfile(trace, d/"trace.gz")
        (d/"run.json").write_bytes(manifest.canonical(run))
        env = {"PATH":os.defpath,"LC_ALL":"C"}
        with (d/"stdout").open("wb") as out, subprocess.Popen(
                manifest.ARGV, cwd=d, env={**env,"SIM_EVENT_LOG":"1","SIM_CACHE_LOG":"1"},
                stdout=out, stderr=subprocess.PIPE) as proc:
            for row in proc.stderr:
                digest.update(row)
                rows += 1
                if row.startswith(b"C "):
                    ledger.cache(row.split())
                if row.startswith(b"E RETIRE "):
                    _, _, tick, seq = row.split()
                    assert int(seq) == retired
                    retired += 1
                    if retired in (warm_uops, all_uops):
                        snapshots[retired] = ledger.snapshot(int(tick))
            assert proc.wait() == 0
        stdout = (d/"stdout").read_bytes()
        m = report.parse_report(stdout,run)
        repeat = subprocess.run(manifest.ARGV, cwd=d, env=env, capture_output=True, check=True)
        assert stdout == repeat.stdout, "observer changed report"
    first, last = snapshots[warm_uops], snapshots[all_uops]
    assert retired == all_uops
    observed = {k:last["cumulative"].get(k,0)-first["cumulative"].get(k,0) for k in COUNTERS}
    observed.update({k+"_at_start":v for k,v in first["inventory"].items()})
    observed.update(last["inventory"])
    observed.update(instructions=n-warm, cycles=last["cycle"]-first["cycle"], cond_branches=cond,
                    retry_unresolved=sum(last["inventory"].values()),
                    retry_unresolved_at_start=sum(first["inventory"].values()))
    compare_fields(observed,m)
    parsed = json.loads(stdout)
    assert parsed["window"] == {"kind":"retired-macroinstructions","start_instruction":warm,
        "end_instruction":n,"start_cycle":first["cycle"],"end_cycle":last["cycle"]}
    assert observed["retry_issued"] and observed["retry_unresolved_at_start"]
    return {"run":run, "report":parsed, "event_stream_sha256":digest.hexdigest(),
            "stderr_rows":rows, "observer_stdout_sha256":hashlib.sha256(stdout).hexdigest(),
            "observer_off_stdout_identical":True,"uop_boundary_counts":[warm_uops,all_uops],
            "independently_matched_metrics":observed,
            "negative_controls":negative_controls(run, parsed, observed)}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("build", type=Path)
    p.add_argument("assets", type=Path)
    p.add_argument("--evidence", type=Path)
    args = p.parse_args()
    b = manifest.read_json(args.build)
    result = check(b, args.assets/b["sha256"])
    if args.evidence:
        args.evidence.write_bytes(gzip.compress(json.dumps(result, sort_keys=True).encode(),mtime=0))
    print(result["report"]["window"], result["stderr_rows"], "event rows;",
          len(result["independently_matched_metrics"]), "independently matched metrics")
