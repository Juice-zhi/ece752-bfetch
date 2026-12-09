# Letting a suppressed B-Fetch load try again

## Engineering report

A prefetcher learns whether a prediction helped only after it issues a request. In the original filter, two unused fills can move a newly observed load into a state where further candidates are discarded. If the address predictions subsequently improve, the filter can miss the change in workload phase. A periodic retry gives a blocked candidate an opportunity to produce new evidence. It does not guarantee that a particular load will recover.

The architectural reference for **disabled** retry is B-Fetch with the per-load filter enabled and `probe=0`. The implementation reference is revision `1700180f864a2bc9a36183a3c2252bf6605d7f79`. The repository imported the experimental `probe=N` rule in `9dd961f`. The contribution here is to specify that rule as an extension, preserve its operational meaning, and verify its effects through L1 feedback. Historical v2 already exercised one-in-64 retry. [Project status report](../status_report.json) · [Simulator design](../bfetch_design.md)

### From candidate to recovery

1. **Predict an address.** On branch decode, the lookahead engine walks predicted blocks. The BrTC identifies branches and the MHT supplies load history. `BFetch::generate` reads the ARF value available at the modeled lookup cycle. Each primary address and each enabled spatial neighbor contributes a separate cache-line candidate. Spatial candidates inherit the representative load PC for that MHT register entry.
2. **Read confidence.** The PC indexes one three-bit saturating counter in each of three 2,048-entry untagged banks. The threshold is inclusive. From initial values (2, 2, 2), a useless fill changes the sum from 6 to 3, which still passes. A second changes it to 0, which blocks. This example assumes no intervening training or alias interference. An already outstanding ordinary request or another PC hashing to shared counters can change the decision later.
3. **Select the retry.** With the filter on, every candidate that fails the sum test is a blocked opportunity. At period 64, the 64th, 128th and successive multiples in the *global ordered stream of blocked candidates* are eligible. A filter pass, an ARF miss and a cycle without candidates do not advance that stream. Candidate generation order breaks ties. An eligible duplicate consumes its opportunity even if it is discarded. Per-PC retry, a periodic cycle pulse and “one in 64 L1 transactions” describe different mechanisms.
4. **Compete for resources.** The selected candidate passes into the ordinary recent-address, queue-duplicate and capacity checks. Queued requests carry their producer PC. A request reaches L1 only if the existing drain logic finds a load/store issue slot within its age window. A hit on a resident or pending line is redundant and leaves ownership with the original fill. A last-level miss uses the existing memory service model. With finite bandwidth, the model reserves a later slot under contention.
5. **Train on the outcome.** On a first demand touch, including a late touch, L1 supplies useful feedback for the original fill. Replacement of an untouched line supplies useless feedback. Updates saturate each bank independently in [0, 7]. A positive transition that crosses the threshold directly reopens the attributed load's gate at that instant. Other PCs can benefit or lose confidence through aliasing. Recovery does not establish that the load subsequently executes, avoids eviction, or improves IPC.

Source entry points are `BFetch::generate`, `candidate`, `filter_feedback`, and the prefetch queue in [bfetch.h](../../cbp2025/lib/bfetch.h), [uarchsim_t::drain_prefetches](../../cbp2025/lib/uarchsim.cc), and [cache_t::access](../../cbp2025/lib/cache.cc).

### Configuration

From the repository root, build the TAGE-SC-L simulator and run a matched integer-sample comparison in a fresh directory:

```bash
make -C cbp2025 clean && make -C cbp2025 -j4 cbp
out=$(mktemp -d)
for n in 0 64; do
  cbp2025/cbp -b -N -B oracle -K "brtc=4096,mht=2048,width=4,probe=$n" \
    cbp2025/sample_traces/int/sample_int_trace.gz > "$out/oracle-$n.log" || exit 1
done
```

`-b` makes the core ignore branch mispredictions. `-N` disables the stride prefetcher. `-B` selects the independent lookahead engine's predictor. Use `tournament` for the local tournament model and `core` for the predictor linked into the simulator. The project-specific RUNLTS source is absent from this revision. The frozen `bin/cbp_runlts_v5` can exercise the earlier policy. New instrumentation requires a source build with the modified RUNLTS predictor. The default retry interval is zero. A positive interval such as 1, 16 or 64 is a command-line setting, with no recompilation. Changing the interval does not require changing the threshold, table capacities, path-confidence estimator or register-value model.

### Interpretation boundaries

The retry gate receives the filter decision and the candidate order. Trace truth can drive the oracle and score addresses. It does not supply a retry verdict. The core lookahead predictor still uses its read-only prediction interface. The simulator assigns event times during trace traversal and can process cache accesses out of timestamp order. Reproducing its baseline preserves this timing approximation. It does not validate a hardware feedback schedule cycle by cycle.

The extension can change which ordinary requests get through after recovery, which accesses hit, and how requests contend for lanes, queue space, cache capacity and bandwidth. Count both probe attempts at L1 and paired changes in total traffic. Adding the number of issued probes to disabled traffic would miss these indirect effects. Programmer-visible correctness is outside the trace simulator's validation scope.


PC zero is a reserved “unknown owner” in the baseline cache feedback protocol. A tagged probe for PC zero can have an observed L1 outcome, but it cannot train that PC using this protocol. Ordinary B-Fetch, stride and probe feedback retain the same ownership boundary. A hardware implementation that supports all PC encodings can represent producer validity explicitly.

### Verification and measured effects

The synthetic tests exercise the case motivating the change: a load is suppressed by two untouched evictions, receives useful probe feedback, crosses back above threshold, is suppressed again by delayed feedback, and recovers a second time. A separate case replaces the producer's MHT entry while the request is outstanding. These are controlled event sequences, not workload performance measurements. [Synthetic fixtures and expected results](synthetic.md)

On the bundled integer trace, oracle B-Fetch at `probe=64` made 4,570 candidates eligible and issued 3,560 probes. Three useful probe outcomes reopened three distinct producer PCs. Each PC subsequently passed the ordinary filter. The paired change in total L1 prefetch requests was +1,286, and timing improved by 865 simulated cycles. On the bundled floating-point trace the oracle issued 335 probes with zero useful outcomes observed by trace end and no change in cycles. Across 16 matched configurations, all pre-existing simulator output agreed with the reference, and the two revised reports per configuration agreed including new counters. The frozen RUNLTS predictor showed repeat-to-repeat variation. [Trace matrix, raw evidence and remaining RUNLTS check](verification.md)

The archived 4%-to-23% result uses the geometric mean of oracle IPC divided by **no-prefetch IPC** on 16 traces selected by retry-enabled gain. Over all 105 traces those gains were 0.81% with retry off and 2.60% at 64. Twenty-five retry-enabled workloads ran more than 1% slower than no prefetching. The result supports a recovery mechanism and motivates studying which traffic helps. It does not establish a generally optimal interval. [Archival inputs, analysis, figure and CAE reproduction](history.md)

### Research artifacts

| For this question | Use |
|---|---|
| Which alternatives were rejected and why? | [Decision log](decisions.md) · [Changelog](changelog.md) |
| What state and logic are needed at fixed 64, and what limits throughput? | [Hardware and timing audit](hardware.md) · [Editable diagram atlas](diagrams/README.md) |
| How should a simulator log be interpreted? | [Counters, denominators and conservation equations](metrics.md) |
| Can the result be checked or rerun? | [Trace-based verification](verification.md) · [Synthetic verification](synthetic.md) · [Build manifest and raw archives](../../results/retry_sample) |
| Which evidence belongs in the December presentation? | [Seven-slide outline](presentation.md) · [Per-trace archival data](archive.csv) |

The remaining empirical checks require the team's modified RUNLTS sources and the original training traces. The archived comparisons span differently labeled builds and the 16-trace cohort was selected using the treatment outcome. A same-build paired rerun can address the build uncertainty. A predeclared population or independent traces would address selection bias. Physical port pressure, critical path, power and area remain unmeasured.
