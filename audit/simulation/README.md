# Controlled experiments through the simulator executable

## High severity — a future cache access can change the ordinary gate

One static load and one nonconditional branch suffice. In the compact 1,802-instruction loop the load at 0x1020 immediately precedes the branch. The initial value of each of its three counters is 2. The threshold for their sum is 3. All feedback in this trace updates the same three cells together.

| N=1, selected candidate | Feedback already applied by host | Counter in each table at the modeled candidate time | Counter the candidate actually reads |
|---|---|---:|---:|
| Cycle 159 | Unused ordinary events stamped 155 and 165 | 1 | 0, gate blocked |
| Cycle 216 | The two unused events and a useful probe event stamped 222 | 0 | 1, gate open |

The feedback stamp is the **beginning** of the L1 access that discovered the demand use or replacement. Even a zero-cycle tag lookup cannot deliver its outcome before this stamp. The observer records the candidate's compute/availability cycle and its actual gate. At N=1 there are 177 candidates and 138 feedback events. Replaying every host-order update reproduces all 177 gate decisions. Removing future-stamped updates from each host prefix changes 58. Replaying the entire original event stream sorted by access time, including events discovered later by the host, also disagrees on 58. Each replay uses the original closed-loop event stream. A changed decision could generate different future events. The access-time feedback sequence itself is monotone in each of the four observed runs. The table shows two inversions that persist even after including every event available in simulated time. This input has no competing load PC, conditional direction prediction, stride prefetcher, data-address oracle, or finite main-memory bandwidth. Observer and unmodified stdout are byte-identical for each of its four N values.

The load accesses L1 immediately when its execution time is calculated in uarchsim.cc:582–607. The driver drains the cache feedback vector into B-Fetch at 656–661. The next branch calls on_branch_decode at 821–829. B-Fetch computes the modeled candidate time at bfetch.h:709–713 and consults already-mutated counters at 557–561 and 575–584. Feedback carries PC and two booleans at cache.h:65–69. The L1 records demand and eviction outcomes at cache.cc:117–123 and 151–155. Both reference and implementation use this scheduling model. The baseline-to-implementation driver diff at uarchsim.cc:433 and 660 carries the new tag through the existing causal path. [Pipeline](../../cbp2025/lib/uarchsim.cc) · [B-Fetch](../../cbp2025/lib/bfetch.h) · [Cache](../../cbp2025/lib/cache.cc) · [Observed gate replays](timing.json)

A separate diagnostic build buffers known feedback by access time, releases entries with timestamps at or before the next candidate in increasing time and preserves tie order. It flushes any already-discovered remainder at EOF for accounting. This closed-loop perturbation can consume a late-discovered event only after discovery, and leaves the rest of the simulator's out-of-order cache processing in place. It establishes sensitivity and provides no corrected hardware performance estimate.

| Compact trace | Original cycles | Deferred cycles | Original → deferred B-Fetch issues | Original → deferred useful probe events |
|---|---:|---:|---:|---:|
| N=0 | 6,046 | 6,046 | 2 → 6 | 0 → 0 |
| N=1 | 5,106 | 5,106 | 138 → 138 | 29 → 15 |
| N=7 | 5,811 | 5,763 | 26 → 30 | 0 → 0 |
| N=64 | 6,046 | 5,999 | 4 → 8 | 0 → 0 |

At N=1, threshold crossings attributed to probes also change from 29 to 14. The long-loop control retains the same reported cycles, total issues and useful probes at N=0, 1, 7 and 64 under this perturbation. Schedule cache events, updates and gate decisions in modeled time with explicit same-cycle ordering, then rerun both patterns and check per-event timestamps. Removing one premature feedback path does not validate demand/prefetch tag and replacement ordering. [Diagnostic intervention](defer-feedback.py) · [All outcomes](results.csv)

## Enabled retries in a controlled phase change

The long loop has 180 iterations, 56 instructions per iteration and two setup instructions. A register-offset load uses base r1, which advances by 4 KiB per iteration, and offset register r3. The offset cycles through seven values for the first 100 iterations, then becomes zero. B-Fetch learns from the first source register and an offset at commit. Each register-offset load has one static PC. All runs use tournament lookahead, maximum depth 1, one instruction fetched per cycle, a 16-entry window, an unconditional backedge and disabled stride. The 512-byte direct-mapped L1 forces conflicting addresses to compete. The generator specifies dynamic values directly. This synthetic input diagnoses behavior and supplies no benchmark performance estimate.

| Phase change | Cycles | B-Fetch issued | Probe eligible / issued | Useful / unused probes | Reopened owner later allowed |
|---|---:|---:|---:|---:|---:|
| N=0 | 18,552 | 2 | 0 / 0 | 0 / 0 | 0 |
| N=1 | 16,340 | 178 | 98 / 98 | 1 / 97 | 1 |
| N=7 | 16,340 | 94 | 14 / 14 | 1 / 13 | 1 |
| N=64 | 17,180 | 52 | 2 / 2 | 1 / 1 | 1 |

All 14 synthetic baseline/revised pairs have identical complete stdout after removing only the revised Retry lines. This includes enabled periods and the compact tests exhibiting the timing flaw. The pre-existing periodic override therefore already provides the demonstrated behavior. At N=64, changing the offset throughout produces two unused probes and no recovery. Holding it at zero throughout produces no eligible probe and 178 ordinary issues. Bypassing the filter gives 178 total issues, zero probes and 16,340 cycles for both N=0 and N=64. These controls distinguish the retry-mediated path from general address prefetching. Original results and generated source are available for each case. [Raw process reports](runs.jsonl.gz) · [Trace generator](make-trace.py)

For an independent timeliness check the always-stable trace starts counters at zero and uses a deliberately unreachable threshold of 22, with period 1. All 178 issues are probes and all 178 gain useful credit. With one-cycle main memory none of the 178 is late. With 40-cycle memory all 178 are late. One eligible request remains unissued at EOF in both runs. Ordinary B-Fetch and stride issue zero, so aggregate L1 lateness is probe-specific in this experiment. In mixed runs the probe-specific split is unavailable. Demand consumption can still save part of a miss latency even when late. A useful event alone gives neither the time saved nor a causal per-probe speedup. [Counter definitions in code](../../cbp2025/lib/cache.cc) · [Measured controls](results.csv)

## Medium severity — enabled regression can pass with the L1 provenance connection severed

The stock component fixture issues probes, evicts a line, consumes a late line, changes scores, and explicitly verifies the fill owner. Its submit and delivery wrappers at tests/retry.cc:84–95 call the cache and filter themselves. The default sample regression omits the period or omits B-Fetch entirely. The interval CLI check requires zero eligible requests even in its accepted enormous-interval case. The separate trace comparison does cover enabled N=64 and N=7, but tests the revised post-L1 counters chiefly with upper bounds and removes every new Retry line from its baseline comparison. An erased probe tag keeps ordinary PC training intact and can satisfy all these bounds. An enabled full-executable case with exact positive useful and unused outcomes detects this wiring error. [Synthetic lifecycle](../../tests/retry.cc) · [Default configurations](../../scripts/check_sample_regression.py) · [Interval CLI](../../tests/check_retry_cli.py) · [Full-report comparison](../../scripts/check_retry_traces.py)

We rebuilt the evidence checkpoint with exactly one argument changed at uarchsim.cc:433. Passing false in place of p.probe preserves the PC and leaves the filter's ordinary learning active. The stock component checker passed in its two fresh processes. The stock collector completed 32 real simulator runs, and its comparison against the historical native reference reported **PASS for all 16 configurations and repeat pairs**. In the fresh defective INT oracle N=64 run, all 3,560 tagged issues were counted upstream. The counters for L1 redundancies, useful probe feedback and direct main-memory requests all read zero. The unmodified historical report recorded 2,418, 3 and 806. The controlled N=64 trace also lost its single useful and single unused outcome while retaining two issued retries. Exact outcome assertions on that input detect the fault. Pin such full-executable assertions in CI, including a finite-bandwidth case with a known nonzero direct wait, alongside the existing component and conservation checks. This is a demonstrated test gap. The shipped driver passes the tag. [One-line change and stock checker receipt](tag-loss.json) · [Fresh two-trace mutant reports](tag-loss-runs.jsonl.gz) · [Fresh controlled failure](tag-loss-control.json.gz)

### Scope of the zero-register timing issue

The simulator's B and C source-readiness guards check the A register number at uarchsim.cc:203,210,558,565. We decoded every micro-op in both bundled traces with the production TraceReader. Among 1,138,403 INT and 1,313,295 FP micro-ops, zero have A equal to architectural zero with a valid nonzero-register B or C. Neither sample exercises the consequential case. Check the full corpus before attributing any of its timing to this fault. The independent corrected-build witness exercises the lost dependency directly. [Counter](operand-count.cc) · [Full decoded counts](operand-count.txt) · [Corrective-build witness](../timing/dependencies.py)

## Reproduction

From the repository root use Python with assertions enabled, GNU Make, a C++17 compiler and zlib development files. These commands use disposable directories. The scripts extract immutable source revisions and apply the observation or delay intervention only to disposable copies.

```sh
scratch=$(mktemp -d)
python3 audit/simulation/reproduce.py "$scratch/builds" "$scratch/evidence"
python3 audit/simulation/test-tag-loss.py "$scratch/tag-test" "$scratch/evidence"
```

A second run from four freshly extracted source trees reproduced results.csv, timing.json and the entire compressed raw archive byte for byte, including all four binary hashes. The first command runs 62 simulator processes across 14 input/configuration combinations. Each revised and deferred case runs twice in fresh processes with exact stdout comparison. Raw JSONL contains the complete command arguments, counts, binary and generated-input hashes, toolchain, source identities, output and observer streams. The CSV contains each unique configuration/build result. Thresholds and expected nonzero counters in the runner make the observations falsifiable. A parameter-search prototype with a displacement alternating every second iteration failed to suppress this PC at this geometry. Seven displacements produced the intended changing phase. The choice is deliberate test construction, with no inference to the prevalence of phase changes in real workloads.

The operand-prevalence check uses the implementation trace reader, including instruction cracking.

```sh
g++ -std=c++17 -O2 -DGZSTREAM_NAMESPACE=gz -Icbp2025 -Icbp2025/lib \
    audit/simulation/operand-count.cc cbp2025/lib/gzstream.cc -lz -o "$scratch/count-operands"
"$scratch/count-operands" cbp2025/sample_traces/int/sample_int_trace.gz cbp2025/sample_traces/fp/sample_fp_trace.gz
```

The second Python command injects one dropped provenance bit only in a disposable native build. It runs the repository's original synthetic fixture and full two-input/two-repeat reference comparison. Use a new evidence directory or remove the generated tag-loss archive when repeating, as the original collector uses exclusive creation. [Controlled checks](reproduce.py) · [Handoff test](test-tag-loss.py)
