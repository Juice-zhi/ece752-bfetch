#!/usr/bin/python3
"""Transport-only executable. Decode bundled sample records and emit synthetic counters."""
import gzip
import hashlib
import json
from pathlib import Path
import sys

# Independent producer fixture: no imports from the validator or project checkout.
BUNDLED = {
    "2bb41fdbd05e67c4f2cc40edfab9a963d2d1c101b4492e7771bb5cc085d2ce2c": "fp/sample_fp_trace.gz",
    "b0f1389085ff737b813b58e03950e45060df29e58cf1433b07f9556800edd810": "int/sample_int_trace.gz",
}


def record_count(data):
    """Walk complete encoded macroinstructions using cbp2025/lib/trace_reader.h."""
    pos = 0
    n = 0
    while pos < len(data):
        kind = data[pos + 8]
        if kind == 8 or kind > 11:
            raise ValueError("invalid instruction class")
        pos += 9
        if kind in (1, 2):
            pos += 10 + (kind == 2)
        if kind in (3, 4, 5, 9, 10, 11):
            taken = data[pos]
            if taken > 1:
                raise ValueError("invalid taken flag")
            pos += 1 + 8 * taken
        pos += 1 + data[pos]
        outputs = data[pos]
        pos += 1
        regs = data[pos:pos + outputs]
        pos += outputs + 8 * (outputs + sum(32 <= reg < 64 for reg in regs))
        n += 1
    if pos != len(data):
        raise ValueError("partial terminal instruction")
    return n


def build_report(run, trace: Path):
    if run["purpose"] != "transport":
        raise ValueError("fixture supports transport runs only")
    blob = trace.read_bytes()
    digest = hashlib.sha256(blob).hexdigest()
    name = BUNDLED[digest]
    total = record_count(gzip.decompress(blob))
    e = run["effective"]
    start = e["warmup_instructions"]
    instructions = total - start
    period = e["retry_period"]
    # A single synthetic grant verifies enabled transport; no cycles or events
    # here come from a simulated microarchitecture.
    issued = int(period > 0)
    phase = e["retry_phase"]
    opportunity = period - phase if issued else 0
    m = {
        "instructions": instructions, "cycles": instructions, "cond_branches": 0,
        "cond_mispredictions": 0, "bfetch_issued": issued, "stride_issued": 0,
        "l1_prefetch_accesses": issued, "l1_prefetch_misses": issued,
        "l3_prefetch_accesses": issued, "l3_prefetch_misses": issued,
        "llc_read_fills": issued, "memory_requests": issued,
        "memory_read_bytes": issued * e["llc"]["block_bytes"], "memory_wait_cycles": 0,
        "ldst_contention": 0, "blocked_candidates": opportunity,
        "retry_opportunities": opportunity, "retry_eligible": issued,
        "retry_recent_duplicates": 0, "retry_queue_duplicates": 0, "retry_queue_full": 0,
        "retry_queued": issued, "retry_expired": 0, "retry_issued": issued,
        "retry_queue_at_start": 0, "retry_queue_pending": 0, "retry_redundant": 0,
        "retry_useful": issued, "retry_unused": 0, "retry_unresolved_at_start": 0,
        "retry_unresolved": 0, "retry_ldst_putbacks": 0, "retry_memory_requests": issued,
        "retry_memory_wait_cycles": 0, "retry_recovered_pcs": 0, "retry_recovered_later_allowed_pcs": 0,
        "retry_phase_at_start": phase, "retry_phase_at_end": 0,
    }
    for census in ("retry_unlooked_up", "retry_untouched_pending", "retry_untouched_resident", "retry_feedback_pending"):
        m[census] = m[census + "_at_start"] = 0
    for origin in ("retry", "prefetch"):
        for kind in ("first_load_touch", "first_store_touch", "first_forwarded_touch", "data_timely", "data_late"):
            m[origin + "_" + kind] = issued if kind in ("first_load_touch", "data_timely") else 0
    return {
        "schema": "bfetch-report-v2", "purpose": "transport", "argv": sys.argv,
        "run_id": run["run_id"], "binary_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "trace": {"name": name, "bytes": len(blob), "sha256": digest, "instructions": total},
        "effective": e, "termination": {"reason": "clean-eof", "decoded_records": total,
                                       "retired_instructions": total},
        "window": {"kind": "retired-macroinstructions", "start_instruction": start,
                   "end_instruction": total, "start_cycle": start, "end_cycle": total},
        "metrics": m,
    }


if __name__ == "__main__":
    if sys.argv[1:] != ["--campaign-input", "run.json", "trace.gz"]:
        sys.exit("expected --campaign-input run.json trace.gz")
    manifest = json.loads(Path("run.json").read_bytes())
    print(json.dumps(build_report(manifest, Path("trace.gz")), sort_keys=True, separators=(",", ":")))
