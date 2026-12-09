"""Replay filter decisions in audit/timing/defer.patch events (default banks/threshold)."""
from bisect import bisect_right
from collections import defaultdict
from functools import cache
import hashlib
import json
from pathlib import Path
import sys

@cache
def cells(pc):
    salts = (0x9E3779B97F4A7C15, 0xC2B2AE3D27D4EB4F, 0x165667B19E3779F9)
    return tuple(2048 * t + ((((pc >> 2) * salt) & (2**64 - 1)) >> 53)
                 for t, salt in enumerate(salts))

def update(score, useful):
    return min(7, score + 1) if useful else max(0, score - 1)

def replay(path):
    events = []
    scores = [2] * 6144
    histories = defaultdict(list)
    maxima = defaultdict(list)
    digest = hashlib.sha256()
    summary = dict(
                   feedback=0, candidates=0, score_with_future=0, gate_with_future=0,
                   host_allow_without_future_block=0, host_block_without_future_allow=0)
    for line in path.read_text().splitlines():
        fields = line.split()
        if fields[:2] == ["A", "F"]:
            at, fetch, pc, useful, probe = map(int, fields[2:7])
            summary["feedback"] += 1
            digest.update((" ".join(fields[:7]) + "\n").encode())
            events.append((at, "train", pc, useful))
            if pc:
                for cell in cells(pc):
                    histories[cell].append((scores[cell], at, useful, pc, probe))
                    mx = maxima[cell]
                    mx.append(max(at, mx[-1] if mx else 0))
                    scores[cell] = update(scores[cell], useful)
        if fields[:2] == ["A", "C"]:
            at, pc, allow = map(int, fields[2:5])
            digest.update((" ".join(fields[:5]) + "\n").encode())
            events.append((at, "query", pc, allow))
            summary["candidates"] += 1
            actual = sum(scores[cell] for cell in cells(pc))
            assert (actual >= 3) == bool(allow), "host-order replay disagrees with live decision"
            feasible = 0
            excluded = set()
            for cell in cells(pc):
                mx = maxima[cell]
                if not mx or mx[-1] <= at:
                    feasible += scores[cell]
                    continue
                suffix = histories[cell][bisect_right(mx, at):]
                score = suffix[0][0]
                for _, event_time, sign, owner, is_probe in suffix:
                    if event_time <= at:
                        score = update(score, sign)
                    else:
                        excluded.add((event_time, sign, owner, is_probe))
                feasible += score
            summary["score_with_future"] += actual != feasible
            if allow != int(feasible >= 3):
                summary["gate_with_future"] += 1
                key = ("host_allow_without_future_block" if allow
                       else "host_block_without_future_allow")
                summary[key] += 1
                if "first_witness" not in summary:
                    summary["first_witness"] = dict(cycle=at, pc=pc, host_sum=actual,
                        available_sum=feasible, excluded_events=sorted(excluded))
    # Stable sort by timestamp. This second test also includes events delivered later by the host.
    scores = [2] * 6144
    flips = 0
    for _, kind, pc, value in sorted(events, key=lambda e: e[0]):
        if kind == "query":
            flips += int(sum(scores[c] for c in cells(pc)) >= 3) != value
        elif pc:
            for cell in cells(pc):
                scores[cell] = update(scores[cell], value)
    summary["timestamp_order_gate_flips"] = flips
    assert summary["candidates"] and summary["feedback"]
    summary["decision_feedback_sha256"] = digest.hexdigest()
    return summary

if __name__ == "__main__":
    print(json.dumps({Path(p).stem: replay(Path(p)) for p in sys.argv[1:]}, indent=2))
