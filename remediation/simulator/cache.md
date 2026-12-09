# Cache event contract

The imported core predicts instruction timestamps in trace order. This becomes observable when a later host call can allocate an earlier architectural request, evict its tag or credit its owner. Changing callback delivery alone cannot recover the victim or memory transfer. The decisive examples are the [independent cache experiments](../../audit/cache/README.md) and the [paired live feedback fence](../../audit/timing/README.md). The pre-change access and replacement implementation is pinned [here](https://github.com/Aidan-Liaw/ece752-bfetch/blob/0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb/cbp2025/lib/cache.cc#L81).

## Lookup and completion

A request submitted at cycle T has a tag decision at T plus this level's configured search latency. A resident hit completes there. A miss owns an outstanding entry keyed by this level's entire block number. A second lookup before data returns merges and retains the first owner's request type, representative PC and probe bit. The first lookup starts a lower-level search at its decision cycle. The last-level miss reserves one aligned bandwidth bucket and completes after the configured memory latency. Independent L1D sublines can merge at a larger LLC block. The shared timeline includes instruction-cache requests into the shared L2. Time never reverses after a cycle has been serviced.

Fills allocate resident ways upon return. An in-flight transfer occupies a separate modeled pending entry and survives intervening fills or conflicting addresses. This removes the inherited eviction of a future tag while preserving the unbounded miss-status approximation. A fill uses an invalid way first. With a full set it replaces the least recently used valid way. The chosen insertion policy places it at the specified MRU or LRU end. A resident hit promotes its line, including a redundant prefetch. A match against an outstanding entry cannot reorder resident lines. A merged demand makes the returning line MRU. Equal-cycle fills follow stable enqueue order. Available fills precede lookups, then deeper-level results precede higher-level lookups; within a level the queue serves demand before stride before B-Fetch. Requests of equal priority retain submission order. A zero-latency child/return caused by a lookup follows its cause. A submission made in a later core phase can only observe earlier phases' completed work.

## Accounting and visibility

The legacy useful event is the first modeled demand tag touch (including a pending merge, store allocation or fully SQ-forwarded load). Its timestamp is the lookup cycle. Untouched eviction is dated at fill replacement. A known B-Fetch source includes architectural PC zero. Stride has a distinct source and produces no B-Fetch training. The cache caches owner identity with the pending/resident allocation, independent of any subsequent MHT reuse. Feedback is delivered by the core at its defined phase. There is no added physical wire-delay estimate.

Data-use counters count the first response per prefetch allocation to a load requiring cache bytes. Store allocations and forwarded-only loads can take first-touch credit while leaving that first data use available. A demand that meets a pending fill is late. Timely use means its data was resident at lookup. Neither event assigns isolated saved cycles. The matched simulation must establish whole-system cycle differences.

All retention is until the core's declared observation boundary. Unresolved issued probes, pending lookups, and feedback in transit have distinct counts. Throughput remains one LLC block per aligned bucket, including adjacent starts on opposite sides of a boundary. No dirty writeback, finite MSHR, return-port limits or backpressure is added. Hardware would need those structures, storage for the owner's PC/source through return, and arbitration of simultaneous requests, fills and feedback writes.

## Findings and consequences

| Checkpoint source | Confirmation and correction | Regression |
|---|---|---|
| [Recursive access and immediate tag install, lines 135–166](https://github.com/Aidan-Liaw/ece752-bfetch/blob/0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb/cbp2025/lib/cache.cc#L135) | In the audit's one-level setup, submitting demand@100 before probe@5 made data available at 251. In the fixed model both submissions produce the same owner, positive feedback at 101, and demand response at 156. Reversing modeled timestamps makes the probe redundant. | `order`, `hierarchy`, `differential` |
| [Tag match, rank and victim selection, lines 94–132](https://github.com/Aidan-Liaw/ece752-bfetch/blob/0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb/cbp2025/lib/cache.cc#L94) | An invalid way can survive a replacement at LRU insertion. Cold fills now use both available ways. Ranks always form a permutation. A pending return has no resident way until its fill event. Hits to resident lines still promote the existing owner. | `replacement`, independent MRU-to-LRU list |
| [Ownership, lines 112–125](https://github.com/Aidan-Liaw/ece752-bfetch/blob/0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb/cbp2025/lib/cache.cc#L112) | Representing stride and B-Fetch with the same zero PC silently prevented training an architectural PC of zero. Source kind now identifies B-Fetch independently of PC/probe. A pending L1 request merges at the LLC without changing the LLC transfer owner. | `sources`, `hierarchy`, retry MHT replacement and alias fixture |
| [First-touch, SQ and store calls, lines 597–628 and 685–696](https://github.com/Aidan-Liaw/ece752-bfetch/blob/0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb/cbp2025/lib/uarchsim.cc#L597) | A first-touch signal can arise on a store or fully forwarded load. Keep its training semantics and print first-touch classes and first cache-data response as separate metrics. The driver determines forwarding per L1 subline. | `sources`, trace-level forwarding controls |
| [Empty destructor and allocation, lines 46–65](https://github.com/Aidan-Liaw/ece752-bfetch/blob/0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb/cbp2025/lib/cache.cc#L46) | Replace leaked per-set arrays with a contiguous owning vector. Destruction of the last attached cache releases pending events and completion closures. | LeakSanitizer on repeated construction/destruction of 128 randomized machines plus directed cases |
| [Memory bandwidth, lines 30–61](https://github.com/Aidan-Liaw/ece752-bfetch/blob/0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb/cbp2025/lib/cache.h#L30) | Chronological LLC arrivals allow one next-bucket counter. At W=20, arrivals at 19/20/20 still start at 19/20/40. This is a retained approximation of aggregate transfers. | `hierarchy`, two-request pressure fixture |

The production API accepts requests and separately advances the shared clock. A callback observing a tag receives the resident-hit flag. The completion callback receives the actual response cycle. All levels use one timeline owned by the hierarchy. A request older than the processed clock raises a logic error. There is no synchronous latency-returning access path. The checkpoint audit witnesses remain immutable and compile against the checkpoint source. The ordinary retry fixture now uses the asynchronous API, advances through actual return cycles, and expects the attributed PC-zero recovery.

Statistics retain the earlier meanings of misses (allocating requests), redundant prefetch (resident hit or pending match) and useful/late/unused. The first-touch time is now causal and replacement occurs at fill. Demand latency is accumulated by completed responses with its denominator printed alongside. In a censored ROI this denominator may be smaller than tag accesses. In the `Retry L1` report, the three unresolved counters separately enumerate unlooked-up probes, untouched pending owners, and untouched resident owners. The undelivered count covers signed probe outcomes produced by the cache and waiting for the core. An issued probe is in exactly one of those categories, a redundant lookup, or a delivered useful/unused outcome. A pending line already touched by demand belongs to its first-touch outcome category.

## Reproduction and evidence

Run from the repository root on the branch under test. The standalone check reconstructs the four checkpoint translation-unit files with Git, compiles the actual old witness and compares its entire stdout with the originally archived report. It then rebuilds the new tests twice (optimized and sanitized), checks two fresh optimized processes, and compiles each controlled fault independently. [Raw compiler, program identity, observations and mutation failures](evidence/cache-tests.txt) · [Directed and independent reference tests](tests/cache_events.cc)

```sh
python3 remediation/simulator/tests/check_cache.py
python3 tests/check_retry.py
git diff 0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb HEAD -- cbp2025/lib/cache.h cbp2025/lib/cache.cc
```

The independent single-set reference advances integer ticks, stores a list in replacement order, and keeps separate pending requests and response times. Each tick compares tags, all callbacks, the full feedback sequence and current pending count across 64 seeds × 2 insertion policies × 512 requests. This checks 65,536 requests. The shared-hierarchy witness independently computes the fetch/data merge at cycles 3 and 5 with both responses at 13. It exercises the shared I/D path and a probe receiving credit without originating a DRAM transaction. Additional controls cover zero latency, adjacent bandwidth buckets, same-cycle source priority, merging with a full forwarded load, and EOF before tag, return, or delivery.

Queue depths, bank conflicts and in-flight request limits remain open parameters for a hardware study. A store's relation to individual returned bytes is known only at line/request granularity, and there is no byte-value simulation. “First cache-data response” is one transfer serving required load bytes per original prefetch allocation. It cannot establish a per-byte provenance after stores or an isolated reduction in dependent cycles.

## Passive trace and simultaneous returns

Set `SIM_CACHE_LOG=1` to trace cache events to stderr. Fields, in order, are the literal C, event, modeled cycle, level counted from the LLC at 1, line bytes, incoming kind, incoming level-input cycle, address, incoming PC, incoming probe bit, original owner's kind, owner's level-input cycle, owner's PC, owner's probe bit, and reserved memory start (MEM rows only). SUBMIT records a submission's modeled input time, so a host that queues future work can print SUBMIT rows out of chronological order. ALLOC, MERGE, HIT, MEM, FILL, EVICT, TOUCH and UNUSED report decisions at service time. A MEM row records a bucket reservation and its start. The owner retains the input timestamp at that particular level. For L1D it is the original issue/request time.

An explicit depth-priority control queues the shallower demand lookup **first**. It then submits a prefetch whose deeper lookup hits at the same cycle 24. The deeper result triggers the shallower fill before the demand's lookup. Demand gets a resident hit and a timely data response. A second control has two miss owners fill a single-way set at cycle 6. Both waiters receive their respective results in serial order. The second fill evicts the first owner and remains resident for the demand's cycle-6 tag lookup. Its feedback follows the eviction feedback in the same cycle. Lower hits, memory returns and zero-latency causes all use the same event queue. These cases distinguish the tie policy from merely sorting by modeled timestamp. The trace-disabled and trace-enabled directed binaries print identical stdout. [Production event rows](evidence/cache-timeline.txt)

```sh
python3 remediation/simulator/tests/check_cache.py --trace /tmp/cache-timeline.txt
diff remediation/simulator/evidence/cache-timeline.txt /tmp/cache-timeline.txt
```

## Coverage at the simulator boundary

The pinned repaired [timeline](https://github.com/Aidan-Liaw/ece752-bfetch/blob/773a3bfdc48dd0144030ec2d8f9f683312fbe8ac/cbp2025/lib/cache.cc#L64), [tag lookup](https://github.com/Aidan-Liaw/ece752-bfetch/blob/773a3bfdc48dd0144030ec2d8f9f683312fbe8ac/cbp2025/lib/cache.cc#L192), [fill/replacement path](https://github.com/Aidan-Liaw/ece752-bfetch/blob/773a3bfdc48dd0144030ec2d8f9f683312fbe8ac/cbp2025/lib/cache.cc#L257) and [metric definitions](https://github.com/Aidan-Liaw/ece752-bfetch/blob/773a3bfdc48dd0144030ec2d8f9f683312fbe8ac/cbp2025/lib/cache.cc#L311) implement these tests.

| Required distinction | Witness and observed event |
|---|---|
| Demand-first, prefetch-first, pending and simultaneous returns | Both host submission orders, opposite modeled arrivals, deterministic simultaneous conflicting fills and the deeper return coincident with a newer L1 tag lookup. The eight semantic mutations cover order, invalid victim, insertion rank, frozen owner, future visibility, depth priority, SQ/data distinction and lost probe provenance. [Standalone evidence](evidence/cache-tests.txt) |
| Shared instruction and data path | The normal trace-reader fixture makes instruction fetch win at L2 while a demand is in flight. It asserts the two completion schedules with instruction cache off/on. [Hierarchy fixture](tests/ic_hierarchy.py) |
| Load service versus store allocation and SQ | Eight directed traces force full, partial, split-line, older and younger store outcomes. Probe-specific component checks force one B-Fetch owner to receive first-touch via each source type. Replaying the old full-driver SQ pattern can produce a different first-touch source under the repaired timing. [Store traces](tests/store_timeline.py) · [Matched use-source replays](tests/touch_sources.py) |
| Source attribution, cache interference and cycle benefit | The legacy retry fixture replaces a one-entry MHT, introduces a redundant request with a different PC, then tests aliasing and score recovery. LLC ownership is independent of L1D subline ownership. A first touch or data response cannot by itself establish saved cycles. The paired run supplies that measurement. [Retry fixture](../../tests/retry.cc) · [Matched trace protocol](verification/README.md) |
| End of trace and buffered feedback | Stop at five distinct phases, then drain deliberately. The public probe census moves one unit through lookup, pending, resident and resolved-but-buffered categories. In the mixed case three undelivered events include two probe events and a separate unmarked event. After delivery both transit counts are zero. [Cutoff witness](tests/check_cache_cutoff.py) · [Observed counts](evidence/cache-cutoff.txt) |

The timing diagram's rendered labels and WaveDrom columns were independently compared to the delayed-older-demand trace from the driver. The core reports lane grants at 10 and 14 and issues L1 requests at 11 and 15. The actual cache event stream records the older demand merging at 16, the memory reservation at 23 and all three fills at 63. Both loads complete at 63. Switching both trace observers on leaves the complete stdout byte-identical. [Raw normal-executable event stream, CLI and identities](evidence/cache-figure.json) · [Timing SVG](diagrams/same-line.svg)

```sh
python3 remediation/simulator/tests/check_cache_cutoff.py
python3 remediation/simulator/tests/check_cache_figure.py cbp2025/cbp
python3 remediation/simulator/tests/ic_hierarchy.py cbp2025/cbp
python3 remediation/simulator/tests/store_timeline.py cbp2025/cbp
python3 remediation/simulator/tests/touch_sources.py cbp2025/cbp
```
