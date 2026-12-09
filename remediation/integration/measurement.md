# Measuring an integrated run

`bfetch-report-v2` uses two snapshots of the same live machine. A cold run snapshots cumulative counters and owner inventories before its first fetch. For a warmed run the simulator snapshots immediately after retiring the last piece of the Wth macroinstruction and applying that retirement's training callbacks. The second snapshot follows the same rule at the final macroinstruction. A later retirement at the same cycle can contribute another conditional branch without adding a cycle. A window whose endpoints have the same cycle cannot yield IPC and fails validation. The simulator counts decoded records separately from macroinstruction retirements. The accepted report requires both totals to match the registered input. [Native interface](native-interface.md) · [Campaign contract](../campaign/report-contract.md)

The snapshots cut the ordered event stream even within a cycle. The cache services arrivals and AGEN before retirement. Feedback delivery, B-Fetch candidate evaluation, decode and issue follow retirement. A lookup in an earlier phase can therefore create an outcome still in transit at the ending boundary. The ordinary driver may finish later phases of this cycle while returning from its final step. The native result uses the saved endpoint. The diagnostic text reports some totals after those phases. No eviction or queue drain extends a native window. [Phase order](../simulator/ordering.md) · [Snapshot implementation](../../cbp2025/lib/measurement.cc)

| Observable | Event and interval interpretation |
|---|---|
| Instructions, branches and underlying conditional misses | Count final-piece retirement. The dynamic branch carries its prediction error from fetch. The primary perfect-penalty control still executes and scores the linked predictor. |
| Queue, opportunities and contention | Count blocked candidates at the confidence gate. A sequencer grant precedes duplicate and capacity checks. Issued entries consume an LDST lane. A temporary putback retains queue membership, and expiry removes it. Enumerate actual resident probe entries and read sequencer phase at each boundary. |
| L1 and LLC prefetch accesses and misses | Count typed tag decisions. A miss creates a new pending transfer at this level. A matching resident or pending request cannot replace the original transfer owner. A merged request is excluded from allocating misses. |
| Read traffic and bandwidth | Count allocating demand plus prefetch misses at the LLC. Independently count backing-memory transactions and bytes at admission, including when unlimited bandwidth is selected. Sum the distance from each LLC admission to its reserved start. Probe traffic and wait count the original LLC owner. Downstream changes to other demand traffic enter the paired total. |
| Probe outcomes | Redundancy becomes final at the competing L1 tag decision. An untouched eviction or first touch creates a signed result for the original owner. Useful/unused counters increment when the core delivers it. At either boundary enumerate probes awaiting an L1 lookup, untouched pending owners, untouched resident owners and buffered probe feedback. Their sum is the unresolved count. Each unit has exactly one current location. |
| PC recovery and ordinary passes | A marked positive feedback crossing the confidence threshold adds the owner's PC to a measurement-only set. The first subsequent ordinary pass for this PC in this window qualifies even if the queue denies admission. Clear only those observer sets at warmup. Filter and sequencer state, owners and queues carry through. An earlier interval's recovery followed by a pass in this interval contributes zero. |
| All-prefetch and probe first touch | Attribute the first demand tag touch separately to a load requesting cache bytes, a fully SQ-forwarded load or a store allocation. The last two can generate positive training without ever supplying load data. A mixed multi-line operation is classified per subline. |
| All-prefetch and probe data consumption | Count one first cache-data response per original prefetch allocation. A load requiring bytes from a resident line records timely use at tag lookup. A pending demand records late use when the fill delivers its bytes. A touch at one boundary and the delivery later can belong to different windows. |
| Cycle benefit | Derive the cycle and IPC difference from separately executed p0 and p64 runs with identical image, input, policy and retirement coordinates. A single prefetch event cannot assign causality to a particular cycle saved. |

## Directed boundary experiment

The test links the production simulator library and its linked predictor. It injects a candidate with known identity and supplies small dynamic instructions so that the event times can be derived by hand. These synthetic controls do not enter the bundled workload results. At the directed latencies the following executions distinguish the competing measurement choices.

| Stimulus | Expected native observation |
|---|---|
| Cold ALU split into two pieces, then a load | Two macro retirements; probe issues at 1, reaches memory at 6, pending demand merges at 14 and receives late data at 16. One memory transfer of 128 B. |
| Same input, first macro warm | Start at 11 with one untouched pending owner. The measured window has one macro, five cycles, zero memory admissions and one late probe data response. |
| Store allocation with zero-cycle L1 lookup | At 11 store AGEN claims the pending probe before final retirement. Retain one store touch, zero cache-data uses, zero delivered useful outcomes and one buffered positive. The live simulator delivers it later that same cycle. |
| ALU plus demand occupying the sole LDST lane | Probe queues and loses its issue slot at 10. The boundary at 11 has one queued probe; the ROI has zero enqueues, one issue, zero putbacks and one terminal untouched owner. |
| Warmup-only probe recovery plus an ordinary ROI candidate | The filter still allows the candidate. The ROI reports one ordinary issue, zero recovered PCs and zero later-allowed recovered PCs. |
| Delayed fetch followed by tied macro retirements | Two post-warmup instructions include one conditional branch over five cycles. Moving warmup to the first of the tied retirements yields a zero-cycle window and a hard error. |

A separate fresh compile replaces final snapshot reads with live state, drops buffered feedback, discards start queue occupancy, or retains prewarmup recovery IDs. Each mutation must trip its specific expected assertion. The tests also check underlying class counts and independent traffic in the cold and warmed controls. For randomized cache ordering, queue saturation, aliases and recovery crossing controls see the retained component tests. [Witnesses](tests/measurement.cc) · [Mutation harness](tests/measurement_regression.py) · [Recorded outcomes](evidence/measurement-windows.json) · [3A cache and ownership tests](../simulator/cache.md)

```sh
s=$(mktemp -d)
git archive 4ee7d2038ff7bd11155626c90ead6daa980652eb cbp2025 | tar xf - -C "$s"
make -C "$s/cbp2025" -j3 OPT=-O1 cbp
python3 remediation/integration/tests/measurement_regression.py "$s/cbp2025" --mutants
```

## Independent native event recount

A separate replay decodes the complete compressed INT trace in Python to obtain the micro-op indices of the warm and final retired macros. It finds these two retirements in the native event stream. It reconstructs L1 probe submissions, allocating tags, resident and pending owners, buffered feedback, data consumers, and all-stream LLC allocations and memory admissions from the intervening events. The registered positive cache search latencies place probe touch/eviction before that cycle's retirement; the explicit zero-latency fixture above tests the same-cycle cutoff separately. The event consumer has no dependency on the simulator snapshot code. It compares 39 counters and inventory coordinates and the full measurement window against a strictly parsed native report. A second process with both observers off must emit byte-identical stdout. [Independent recount](tests/native_event_window.py) · [Report, raw event digest, expected fields and negative controls](evidence/native-warm-event-recount.json.gz)

The observation uses source `14b7ada`, the registered static Linux ELF, ideal-disjoint disambiguation, oracle lookahead and the linked TAGE predictor with conditional penalties suppressed. Period 16 and initial phase 5 give a positive mechanism control independent of the primary p64 matrix. The native observer produced 12,539,769 diagnostic rows. The interval starts at macro 498,650 in cycle 187,567 and ends at macro 997,301 in cycle 319,140. It carries in two untouched pending and 783 untouched resident probes and ends with 996 untouched residents. There were 8,413 issues, 6,703 redundant requests, 12 delivered useful first touches and 1,487 delivered unused outcomes. Eight probe data responses were timely and four were late. All streams admitted 2,031 reads (259,968 bytes) and accrued 1,590 bandwidth wait cycles. A mutation that lost an outcome failed the strict report validator. Swapping one late and timely probe data response preserved the report's internal accounting but failed the independent event recount.

To reproduce, supply the static build receipt and content-addressed assets from the prescribed build of `14b7ada`. The recount streams the diagnostic rows and retains their SHA-256 rather than committing a bulk log.

```sh
python3 remediation/integration/tests/native_event_window.py "$trial/build.json" "$trial/assets" \
  --evidence "$trial/native-warm-event-recount.json.gz"
```

## Release replay

The warmed INT experiment on release source `87cf77515f15b5d6e60233d688e534cb81ee90fc` matched all 39 independent measurements and both retirement boundaries. Its 12,539,769 event rows had the same SHA-256 as the earlier candidate, `28b7194ebaa22380d589d92fb1dd89dcc839f5543965a97ff142eb34cf9ae497`. The release observer-off process emitted an identical report to the observer-on process, and both negative controls detected their assigned faults. [Release readback, report and event digest](evidence/release-warm-event-recount.json.gz)
