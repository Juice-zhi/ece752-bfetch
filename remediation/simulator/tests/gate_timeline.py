"""Check the published future-feedback witnesses against observable live gate decisions.

Inputs are a pristine cbp and a disposable event-observer build. The observer
records signed feedback at architectural delivery and the actual per-PC gate.
Read-only probes stay outside the release binary. See ../event-verification.md.
"""
import argparse
from functools import lru_cache
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[3]


@lru_cache(None)
def indices(pc):
    # Three multiplicative hashes, word address, truncate to 64 bits, use upper 11 bits.
    return tuple(((pc // 4 * salt) % (1 << 64)) // (1 << 53) + bank * 2048
                 for bank, salt in enumerate((0x9e3779b97f4a7c15, 0xc2b2ae3d27d4eb4f, 0x165667b19e3779f9)))


def parse(events, checkpoint):
    normalized = []
    for line in events.splitlines():
        phase, kind, *rest = line.split()
        assert phase == "A", line
        if kind == "F":
            at, delivery, pc, value, probe = map(int, rest)
            if not checkpoint:
                assert at <= delivery, ("premature feedback", line)
            normalized.append((at if checkpoint else delivery, 0, pc, value, probe))
        else:
            assert kind == "C", line
            at, pc, value = map(int, rest)
            normalized.append((at, 1, pc, value, 0))
    return normalized


def compare(events, checkpoint):
    def score(stream):
        table = [2] * (3 * 2048)
        discrepancies = []
        queries = updates = 0
        for at, query, pc, value, probe in stream:
            cells = indices(pc)
            if query:
                queries += 1
                expected = int(sum(table[i] for i in cells) >= 3)
                if expected != value:
                    discrepancies.append((at, pc, expected, value))
            elif pc or not checkpoint:
                updates += 1
                for i in cells:
                    table[i] = min(7, max(0, table[i] + (1 if value else -1)))
        return discrepancies, queries, updates

    host, nquery, nupdate = score(events)
    # At one cycle all delivered feedback precedes all candidate reads, with a
    # stable order within each kind (saturating writes need not commute).
    ordered = sorted(events, key=lambda e: e[:2])
    expected, _, _ = score(ordered)
    # Count reads of any cell updated in this cycle, and actual flips versus a
    # delayed-write policy, to distinguish phase coverage from mere co-occurrence.
    table = [2] * (3 * 2048)
    before, touched_gates, bypass_flips, first_phase_flip = {}, 0, 0, None
    previous_cycle = -1
    for at, query, pc, value, probe in ordered:
        if at != previous_cycle:
            before.clear()
            previous_cycle = at
        cells = indices(pc)
        if not query and (pc or not checkpoint):
            for i in cells:
                before.setdefault(i, table[i])
                table[i] = min(7, max(0, table[i] + (1 if value else -1)))
        if query and any(i in before for i in cells):
            touched_gates += 1
            old_sum = sum(before.get(i, table[i]) for i in cells)
            new_sum = sum(table[i] for i in cells)
            if (old_sum >= 3) != (new_sum >= 3):
                bypass_flips += 1
                if first_phase_flip is None:
                    first_phase_flip = dict(cycle=at, pc=pc, before=old_sum, after=new_sum)
    assert not host and nquery > 100 and nupdate, (host[:2], nquery, nupdate)
    inversions = sum(a[:2] > b[:2] for a, b in zip(events, events[1:]))
    return {"gates": nquery, "updates": nupdate, "host_mismatches": len(host),
            "regressions_in_phase_or_cycle": inversions, "ordered_gate_mismatches": len(expected),
            "first_mismatches": expected[:3], "same_cycle_cell_reads": touched_gates,
            "write_first_gate_changes": bypass_flips, "first_write_first_change": first_phase_flip}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def run(clean, observer, dest, checkpoint):
    env = {k: v for k, v in os.environ.items()
           if k not in {"BFETCH_AUDIT_OBSERVE", "BFETCH_AUDIT_DEFER", "SIM_EVENT_LOG"}}
    with tempfile.TemporaryDirectory() as directory:
        compact = Path(directory) / "compact.gz"
        generator = runpy.run_path(str(ROOT / "audit/simulation/make-trace.py"))
        compact.write_bytes(gzip.compress(generator["make_loop"]("change-then-stable", True), mtime=0))
        cases = {
            "compact": (["-b", "-N", "-B", "tournament", "-L", "1", "-F", "1,1,1,1,0", "-w", "16",
                         "-D", "9,1,64,1,12,2,64,3,14,4,64,8,40", "-K", "probe=1"], compact, 1802),
            "int": (["-b", "-N", "-B", "oracle", "-K", "brtc=4096,mht=2048,width=4,probe=64"],
                    ROOT / "cbp2025/sample_traces/int/sample_int_trace.gz", 997301),
        }
        if not checkpoint:
            # Faster memory and a wider front end align writeback with lookup.
            # This fixture requires a threshold-changing read after that write.
            cases["same-cycle"] = (["-b", "-N", "-B", "tournament", "-L", "1", "-F", "2,1,1,1,0", "-w", "64",
                                    "-D", "9,1,64,1,12,2,64,3,14,4,64,8,1", "-K", "probe=1"], compact, 1802)
        for name, (flags, trace, count) in cases.items():
            args = [*flags, str(trace)]
            original = subprocess.run([clean, *args], capture_output=True, env=env, check=True)
            obs = subprocess.run([observer, *args], capture_output=True, env=dict(env, BFETCH_AUDIT_OBSERVE="1"), check=True)
            assert original.stdout == obs.stdout and not original.stderr, "observer changed the report"
            inst = re.findall(rb"^instructions\s*= (\d+)$", obs.stdout, flags=re.MULTILINE)
            assert inst == [str(count).encode()], inst
            summary = compare(parse(obs.stderr.decode(), checkpoint), checkpoint)
            if checkpoint:
                assert summary["ordered_gate_mismatches"] and summary["regressions_in_phase_or_cycle"]
            else:
                assert not summary["ordered_gate_mismatches"] and not summary["regressions_in_phase_or_cycle"], summary
            if name == "same-cycle":
                assert summary["write_first_gate_changes"] > 0, summary
            print(name, summary, flush=True)
            if dest:
                # Gzip streams include deterministically reproducible complete event evidence.
                dest.mkdir(parents=True, exist_ok=True)
                prefix = f"gates-{'checkpoint' if checkpoint else 'corrected'}-{name}"
                (dest / (prefix + ".events.gz")).write_bytes(gzip.compress(obs.stderr, mtime=0))
                (dest / (prefix + ".json")).write_text(json.dumps(dict(
                    summary=summary, argv=flags + [trace.name], input_gzip_sha256=sha(trace.read_bytes()),
                    original_elf_sha256=sha(clean.read_bytes()), observer_elf_sha256=sha(observer.read_bytes()),
                    events_sha256=sha(obs.stderr), stdout=obs.stdout.decode()), indent=2) + "\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("clean", type=Path)
    p.add_argument("observer", type=Path)
    p.add_argument("--checkpoint", action="store_true")
    p.add_argument("--raw", type=Path)
    a = p.parse_args()
    run(a.clean.resolve(), a.observer.resolve(), a.raw, a.checkpoint)
