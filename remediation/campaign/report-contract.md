# Simulator report and metric dictionary

The corrected simulator must accept `./simulator --campaign-input run.json trace.gz` in an isolated working directory. The manifest specifies the staged executable, compressed trace, exact effective configuration and report version. Before simulation, reject unknown fields or modes, unsupported ranges, noncanonical aliases, failed trace checks, build-incompatible predictors, and any requested setting that the implementation cannot apply. Select the predictor, policy and seed before allocating modeled state. Register the verified build through the architecture gate in [manifest.py](manifest.py).

Emit one UTF-8 JSON object plus a final LF to stdout, at most 1 MiB. Send human diagnostics to stderr. Repeated object keys, non-finite values, extra members, multiple documents and missing fields fail validation. All counters and boundary coordinates are unsigned 64-bit JSON integers. JSON booleans have a separate type. The authoritative reader and standalone producer example are [report.py](report.py) and [fixtures/simulator.py](fixtures/simulator.py).

| Top-level field | Producer obligation |
|---|---|
| `schema`, `run_id`, `purpose` | Emit the implemented version `bfetch-report-v2`, canonical manifest identity and execution purpose. A transport fixture accepts only `transport`. |
| `argv` | Exact actual ordered argument vector including staged executable and input names. |
| `binary_sha256` | SHA-256 of executing image bytes. On native Linux, hash the running image (e.g. through `/proc/self/exe`). The transport fixture hashes its staged executable script. The supervisor independently checks staged bytes. |
| `trace` | Same object shape as the manifest. Identify the input by registered logical name bound to its digest, compressed bytes and SHA-256, plus decoded record count. Hash the file actually opened. |
| `effective` | Complete effective map obtained from instantiated model, predictor, resources, window and RNG state. Report inactive values using the declared effective schema. An adapter that simply copies input settings into production stdout cannot establish conformance. Compare the actual seed and dependency state across independent known-setting controls. |
| `termination` | Exactly `reason` = `clean-eof`, `decoded_records` and `retired_instructions`. Independently count successfully decoded architectural records and retired architectural instructions (count a split instruction once). Both equal the locked inventory count. Require clean decompression and record boundary, including trailer/CRC checks. Error paths exit nonzero. |
| `window` | Exactly `kind` = `retired-macroinstructions`, `start_instruction`, `end_instruction`, `start_cycle`, `end_cycle`. Values are cumulative boundary coordinates. Start is after the warmup count (zero means reset); end is immediately after the final retirement at EOF. Require expected start/end and both counter differences. |
| `metrics` | Exactly the integer fields below. IPC is computed as measured instructions divided by measured cycles using the same window. |

V2 adds three typed model policies, a bundled-only native validation purpose, and additional event and inventory fields. A v1 producer or v1 archived report fails v2 validation. The original reader and fixture are available in the [Task 3C tree](https://github.com/Aidan-Liaw/ece752-bfetch/tree/cf91cf582542281e1ce7fb59e78f830dd9eda29c/remediation/campaign). Exact policy values, applicability and approval are in [the integrated protocol](../integration/campaign.md).

## Window semantics

Take snapshots at both declared boundaries, in the simulator's specified event order; publish their difference for cumulative counters. The snapshot immediately after the last warmup retirement can split same-cycle events. Count events following this snapshot through the end snapshot, with an explicitly reviewed total ordering for ties. Keep queue occupancy, phase and outcome balances across the warmup boundary. Start/end cycle coordinates must be monotonic with a strictly positive difference for the selected measurement. No post-EOF drain events enter that interval. Preserve raw bytes regardless of acceptance. Separate report versions or explicit future schema extensions are required for additional windows.

## Measurement fields

| Fields | Definition and unit |
|---|---|
| `instructions`, `cycles` | Measured retired macroinstructions and modeled cycle difference. Wall time and trace micro-ops have different denominators. |
| `cond_branches`, `cond_mispredictions` | Conditional direct branches retired in the interval and underlying core predictor errors on those branches. Perfect branch handling can mask their timing cost. |
| `bfetch_issued`, `stride_issued` | Requests that won issue arbitration for the respective prefetcher, including redundant requests. The v2 configurations select one prefetcher or neither. |
| `l1_prefetch_accesses`, `l1_prefetch_misses`, `l3_prefetch_accesses`, `l3_prefetch_misses` | All-prefetch-stream lookups and misses at the corresponding level, including ordinary and retry prefetches. Count at modeled lookup. |
| `llc_read_fills`, `memory_requests`, `memory_read_bytes` | Independent counts of all-stream modeled LLC read fills requested and matching backing-memory read transactions admitted, measured at the same request boundary regardless of bandwidth throttling. Each v2 request accounts for exactly one configured LLC block in bytes. These fields exclude writeback, DRAM command bytes and physical link overhead. |
| `memory_wait_cycles`, `ldst_contention` | Sum of bandwidth reservation delays at memory request admission; number of failed prefetch issue attempts due to occupied LDST lanes. Multiple attempts for a single request can contribute. |
| `blocked_candidates`, `retry_opportunities`, `retry_eligible` | Candidate confidence-gate failures, blocked opportunities advancing an active global sequencer, and sequencer grants. Count before duplicate/resource checks. `blocked_candidates` can be nonzero with retry disabled. |
| `retry_phase_at_start`, `retry_phase_at_end` | Global sequencer counter at each boundary. Increment for each opportunity, granting and wrapping to zero at the period. Zero when disabled. |
| `retry_recent_duplicates`, `retry_queue_duplicates`, `retry_queue_full`, `retry_queued` | Mutually exclusive admission outcomes of an eligible grant, tested in this order. Their sum equals `retry_eligible`. |
| `retry_queue_at_start`, `retry_queue_pending` | Probe entries resident in the prefetch queue at the beginning and end. Initial occupancy + enqueues = issues + expiries + final occupancy. |
| `retry_expired`, `retry_issued`, `retry_ldst_putbacks` | Enqueued probes expiring before issue, issues consuming a lane, and temporary failed issue attempts. A putback retains queue membership. |
| `retry_redundant`, `retry_useful`, `retry_unused` | Exclusive probe dispositions, recorded when visible to the reporting path. Respectively a redundant L1 request, first modeled demand touch of an owned fill, or untouched eviction. A store allocation, late demand or SQ-forwarded load can qualify as a first touch. This metric alone establishes no cycle saving. |
| `retry_unresolved_at_start`, `retry_unresolved` | Independent outstanding probe-outcome counts at each boundary including issued but unclassified requests, owned untouched fills and resolved outcomes pending delivery. Initial outstanding + issues = all three delivered dispositions + final outstanding. Instrument the inventories; computing a residual from the other fields cannot independently test loss. |
| `retry_memory_requests`, `retry_memory_wait_cycles` | Subset of memory admissions and their accumulated reservation delay attributed to a retry as the original transfer owner. In a window starting at reset, direct probe memory requests cannot exceed nonredundant probe issues because each admitted L1 line fits inside one LLC line. A warmed window can include memory admissions for older issues. Net traffic uses the paired difference in all-stream bytes. |
| `retry_recovered_pcs`, `retry_recovered_later_allowed_pcs` | Distinct owner PCs with a probe-induced blocked-to-allowed crossing during the measured interval, and the subset later passing the ordinary gate within that same interval. Attribute recovery to delivered useful feedback. A pass can still be denied issue. |

| Additional v2 fields | Definition and unit |
|---|---|
| `retry_unlooked_up`, `retry_untouched_pending`, `retry_untouched_resident`, `retry_feedback_pending` | End-snapshot counts of issued probes awaiting L1 tag lookup, original pending owners without a first touch, original resident owners without a first touch, and outcomes produced but awaiting delivery. The same four names with suffix `_at_start` represent the start snapshot. At each endpoint their sum equals the independently reconciled unresolved population. |
| `prefetch_first_load_touch`, `prefetch_first_store_touch`, `prefetch_first_forwarded_touch` | First tag touch per original L1 prefetch allocation during the measurement interval, classified by demand requiring cache bytes, write allocation, or load fully forwarded from the SQ on that subline. |
| `prefetch_data_timely`, `prefetch_data_late` | First actual load data response from each original L1 prefetch allocation requiring cache bytes. Timely means resident at tag decision. Late means demand merged with a pending transfer. Attribute at data response. |
| `retry_first_load_touch`, `retry_first_store_touch`, `retry_first_forwarded_touch`, `retry_data_timely`, `retry_data_late` | The preceding events with an original retry-probe owner. Their counts are bounded individually by their all-prefetch counterparts. |

A measured window can have more delivered useful outcomes than tag touches by at most its starting buffered feedback, or more touches than delivered outcomes by at most its ending buffer. From reset, first data responses cannot exceed first touches for the same population and first touches cannot exceed original allocations. Warm windows can consume bytes from a previously touched allocation.

The first-touch and first-data counters use distinct one-shot flags. A warm boundary can split issue, cache lookup, first touch, data response and feedback delivery. The two endpoint inventories retain work from the other side of that boundary. The cycle ratio is evaluated only for a positive elapsed-cycle interval.

Preserve a zero denominator as undefined when computing a rate. Report unresolved queue and fill balances explicitly. An enabled treatment can legitimately have zero grants, useful touches or recoveries on a particular trace. Mechanism validation needs predeclared **positive** controls independent of broad accounting invariants. For example, rerun the [generated trace and dropped-provenance witness](../../audit/simulation/README.md) with the corrected build and an independently derived expected event sequence. Include queue expiry, redundant ownership, pending delivery, forwarding, store first-touch, alternate predictor and both warmup boundaries. Verify request timestamps, decoder counters, native seed initialization and same-cycle arbitration against the simulator/predictor integration specifications before allowing architectural results.

## Compatibility and tests

The checkpoint emits unversioned sectioned text. Some counters cover the full trace while branch tables expose several other windows. It lacks the executable/trace identities, effective manifest, independent measured balances and retirement boundaries required above. Archived text remains available for forensic reconstruction via the audit. A complete historical stdout hash can also serve as a fixed *transport* oracle for a designated native sample. Concatenating sections, renaming a file or wrapping old output in JSON cannot establish fresh architectural provenance.

```sh
python3 -m unittest discover -s remediation/campaign/tests -p test_report.py -v
```

Tests execute the standalone fixture from an isolated directory, read an actual checkpoint report, remove every required field, substitute same-count trace/config identities and malformed windows, mutate each accounting partition, and truncate 100 seeded byte prefixes. They also validate a warm-start carry-in balance. Worker exit and signal checks, asset rehashes, pointer/receipt integrity, complete matrix coverage and refusal to aggregate invalid runs are enforced independently in the runner and analysis suites.
