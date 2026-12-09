"""Read exactly one complete bfetch-report-v2 from a validated run's raw stdout."""
import json

SCHEMA = "bfetch-report-v2"
MAX_REPORT_BYTES = 1024 * 1024
# Event deltas after the start snapshot through the end snapshot.
CENSUS = ("retry_unlooked_up", "retry_untouched_pending", "retry_untouched_resident", "retry_feedback_pending")
USE_TYPES = ("first_load_touch", "first_store_touch", "first_forwarded_touch", "data_timely", "data_late")
METRICS = frozenset("""
    instructions cycles cond_branches cond_mispredictions
    bfetch_issued stride_issued l1_prefetch_accesses l1_prefetch_misses
    l3_prefetch_accesses l3_prefetch_misses llc_read_fills memory_requests
    memory_read_bytes memory_wait_cycles ldst_contention
    blocked_candidates retry_opportunities retry_eligible retry_recent_duplicates
    retry_queue_duplicates retry_queue_full retry_queued retry_expired retry_issued
    retry_queue_at_start retry_queue_pending retry_redundant retry_useful retry_unused
    retry_unresolved_at_start retry_unresolved retry_ldst_putbacks retry_memory_requests
    retry_memory_wait_cycles retry_recovered_pcs retry_recovered_later_allowed_pcs
    retry_phase_at_start retry_phase_at_end
""".split()) | set(CENSUS) | {k + "_at_start" for k in CENSUS} | {
    owner + "_" + kind for owner in ("retry", "prefetch") for kind in USE_TYPES
}


def unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate report field {key!r}")
        result[key] = value
    return result


def invalid_constant(value):
    raise ValueError(f"invalid JSON number {value}")


def check(condition, message):
    if not condition:
        raise ValueError(message)


def fields(obj, names, label):
    check(isinstance(obj, dict) and set(obj) == set(names), f"invalid {label} fields")


def count(value, label):
    check(type(value) is int and 0 <= value <= 2**64 - 1, f"invalid {label}")


def same(left, right, name):
    # Python's dict equality considers True == 1 and 1.0 == 1.
    check(json.dumps(left, sort_keys=True, allow_nan=False) ==
          json.dumps(right, sort_keys=True, allow_nan=False), f"report mismatch for {name}")


def validate_metrics(m, effective, window):
    fields(m, METRICS, "metrics")
    for key, value in m.items():
        count(value, key)
    check(m["instructions"] == window["end_instruction"] - window["start_instruction"] > 0,
          "instruction window mismatch")
    check(m["cycles"] == window["end_cycle"] - window["start_cycle"] > 0,
          "cycle window mismatch")
    check(m["cond_mispredictions"] <= m["cond_branches"] <= m["instructions"],
          "conditional branch accounting")
    check(m["l1_prefetch_misses"] <= m["l1_prefetch_accesses"] and
          m["l3_prefetch_misses"] <= m["l3_prefetch_accesses"], "prefetch cache accounting")
    check(m["llc_read_fills"] == m["memory_requests"] and m["memory_read_bytes"] ==
          m["llc_read_fills"] * effective["llc"]["block_bytes"], "memory transfer accounting")
    check(m["retry_memory_requests"] <= m["memory_requests"] and
          m["retry_memory_wait_cycles"] <= m["memory_wait_cycles"], "origin memory accounting")
    if not m["retry_memory_requests"]:
        check(m["retry_memory_wait_cycles"] == 0, "probe delay without a memory request")
    if not m["memory_requests"] or effective["memory_cycles_per_block"] == 0:
        check(m["memory_wait_cycles"] == 0, "bandwidth delay without a queued memory transaction")
    check(m["retry_ldst_putbacks"] <= m["ldst_contention"], "issue contention accounting")
    check(m["retry_issued"] <= m["bfetch_issued"], "issue origin accounting")
    check(m["retry_recovered_later_allowed_pcs"] <= m["retry_recovered_pcs"] <= m["retry_useful"],
          "producer recovery accounting")
    check(m["retry_eligible"] == sum(m[k] for k in
          ("retry_recent_duplicates", "retry_queue_duplicates", "retry_queue_full", "retry_queued")),
          "eligibility partition mismatch")
    check(m["retry_queue_at_start"] + m["retry_queued"] ==
          m["retry_queue_pending"] + m["retry_expired"] + m["retry_issued"], "queue balance mismatch")
    check(m["retry_unresolved_at_start"] + m["retry_issued"] == sum(m[k] for k in
          ("retry_unresolved", "retry_redundant", "retry_useful", "retry_unused")),
          "outcome balance mismatch")
    for boundary in ("", "_at_start"):
        check(sum(m[k + boundary] for k in CENSUS) == m["retry_unresolved" + boundary],
              "outstanding probe census mismatch")
    for kind in USE_TYPES:
        check(m["retry_" + kind] <= m["prefetch_" + kind], "probe use exceeds all-prefetch use")
    if effective["prefetch"] == "none":
        check(all(m["prefetch_" + kind] == 0 for kind in USE_TYPES), "unexpected disabled prefetch use")
    touches = {owner: sum(m[f"{owner}_{k}"] for k in USE_TYPES if k.startswith("first_"))
               for owner in ("retry", "prefetch")}
    in_transit = touches["retry"] - m["retry_useful"]
    check(-m["retry_feedback_pending_at_start"] <= in_transit <= m["retry_feedback_pending"],
          "probe first touches inconsistent with delivered and buffered feedback")
    period = effective["retry_period"]
    if period:
        check(m["retry_phase_at_start"] < period and
              divmod(m["retry_phase_at_start"] + m["retry_opportunities"], period) ==
              (m["retry_eligible"], m["retry_phase_at_end"]), "retry phase accounting")
        check(m["blocked_candidates"] == m["retry_opportunities"], "retry opportunity accounting")
    else:
        check(all(v == 0 for k, v in m.items() if k.startswith("retry_")), "retry active at period zero")
    if window["start_instruction"] == 0:
        check(window["start_cycle"] == m["retry_queue_at_start"] == m["retry_unresolved_at_start"] == 0,
              "nonempty reset boundary")
        check(m["retry_phase_at_start"] == effective["retry_phase"], "initial retry phase mismatch")
        # Since reset each original prefetch allocation can have one first tag
        # touch and one first load-data response, including a response after a store touch.
        for owner in ("retry", "prefetch"):
            check(m[f"{owner}_data_timely"] + m[f"{owner}_data_late"] <= touches[owner],
                  "prefetch data consumption without a first demand touch since reset")
        check(touches["prefetch"] <= m["l1_prefetch_misses"] and
              touches["retry"] <= m["retry_issued"] - m["retry_redundant"],
              "more prefetch touches than original owners since reset")
        # No pre-window in-flight misses; fixed L1/L2 lines fit within one LLC line.
        check(m["retry_memory_requests"] <= m["retry_issued"] - m["retry_redundant"],
              "more probe memory transfers than nonredundant issues since reset")
    if effective["prefetch"] != "bfetch":
        check(m["bfetch_issued"] == m["blocked_candidates"] == 0, "unexpected B-Fetch activity")
    if effective["prefetch"] == "none":
        check(all(m[k] == 0 for k in ("stride_issued", "l1_prefetch_accesses",
              "l1_prefetch_misses", "l3_prefetch_accesses", "l3_prefetch_misses", "ldst_contention")),
              "prefetch activity in disabled control")
    if effective["prefetch"] == "bfetch":
        check(m["stride_issued"] == 0, "stride active in B-Fetch-only cell")


def parse_report(stdout: bytes, run: dict) -> dict:
    """Return exact integer measurements or raise ValueError. Caller validates the run and receipt."""
    check(isinstance(stdout, bytes) and 0 < len(stdout) <= MAX_REPORT_BYTES, "report size")
    check(stdout.startswith(b"{") and stdout.endswith(b"}\n"), "expected one object followed by one LF")
    try:
        obj = json.loads(stdout.decode("utf-8"), object_pairs_hook=unique_pairs,
                         parse_constant=invalid_constant)
        fields(obj, ("schema", "run_id", "purpose", "argv", "trace", "binary_sha256", "effective",
                     "termination", "window", "metrics"), "report")
        check(obj["schema"] == run["report_schema"] == SCHEMA, "unsupported report schema")
        for k in ("run_id", "purpose", "argv", "effective", "trace"):
            same(obj[k], run[k], k)
        same(obj["binary_sha256"], run["build"]["sha256"], "binary SHA-256")
        fields(obj["termination"], ("reason", "decoded_records", "retired_instructions"), "termination")
        total = run["trace"]["instructions"]
        same(obj["termination"], {"reason": "clean-eof", "decoded_records": total,
                                  "retired_instructions": total}, "terminal counts")
        w = obj["window"]
        fields(w, ("kind", "start_instruction", "end_instruction", "start_cycle", "end_cycle"), "window")
        check(w["kind"] == "retired-macroinstructions", "unknown metric window")
        for k in ("start_instruction", "end_instruction", "start_cycle", "end_cycle"):
            count(w[k], k)
        e = run["effective"]
        check(w["start_instruction"] == e["warmup_instructions"] and
              w["end_instruction"] == total and total - w["start_instruction"] == e["measurement_instructions"],
              "wrong metric boundaries")
        validate_metrics(obj["metrics"], e, w)
    except (RecursionError, OverflowError) as exc:
        raise ValueError("invalid report encoding or nesting") from exc
    return obj["metrics"]
