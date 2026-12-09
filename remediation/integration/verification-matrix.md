# Audit disposition and verification matrix

The independent audit rejected a performance pilot because cache feedback traveled backward in modeled time, lane reservations disappeared and predictor observations changed architectural state. Workload selection and binary identities also confounded the historical estimates. Each entry below names a discriminating control. Passing evidence applies only to the source revision, configuration and boundary tested. [Original audit](../../audit/README.md) · [Forensic IDs and historical evidence](../../forensic/inventory.md) · [Attribution limits](../../forensic/limits.md)

## Simulator and memory

| ID | Failure and discriminating check | Interpretation |
|---|---|---|
| SCHED-GROW | After eight grants at 333 and growth at 480, a ninth exact grant at 333 must fail. Run the unchanged forensic program on both implementations and compare with an absolute-cycle ledger. [Fresh replay](evidence/forensic-scheduler.txt) · [Reference and mutations](../simulator/tests/check_scheduler.py) | Each successful issue consumes one lane. A query consumes none. |
| SCHED-MASK | Reservations at 520 and 776 must coexist. Expiring through 520 must preserve 776. Modulo-only and remap-only historical mutants distinguish two defects. [Replay](tests/forensic_scheduler.py) · [Linked arbitration](../simulator/tests/issue_arbitration.py) | Demand, stride and B-Fetch share LD/ST lanes. ALU lanes have their own width. |
| SCHED-ZERO | A zero-width argument formerly aborted despite advertising unbounded issue. The core now omits that arbiter. [Scheduler contract and checks](../simulator/scheduler.md) | The approved manifest can specify a narrower configuration than the diagnostic CLI. |
| RF-B/C | Place the 32-instruction dependence in A, B or C, with the zero register in other slots. Historical B/C cases fell to 15 cycles. Compare against the independent chain, wrong-slot mutant and younger overwrite. [Lineage comparison](historical-comparison.md) · [Core reference](../simulator/tests/core_timeline.py) | Synthetic instruction reachability is established. Bundled scans found no consequential historical masked instruction. |
| C1 | A pre-allocation tag or future victim alters an earlier request. Test pending merges, both arrival orders and same-cycle fills. Reintroduce future tag visibility and host-order delivery. [Cache reference and mutations](../simulator/tests/check_cache.py) | Waiting on an actual outstanding miss is valid. The model has no finite MSHR limit. |
| C2 | The upstream printed commit-time store lookup disagreed with its execution-time lookup. Test the last store at EOF, old/young stores, byte overlap, split lines and disjoint unresolved stores. [Store cases](../simulator/tests/store_timeline.py) · [Integrated byte oracle and forensic controls](memory-disambiguation.md) | Store AGEN issues write allocation. Buffered release waits for ordered retirement and allocation. The older-store dependence oracle acts at load issue. |
| C3 | L1 feedback could train the filter before its modeled event. Replay actual gate and feedback records in cycle and phase order, including same-cycle read after a saturating write. [Gate reference](../simulator/tests/gate_timeline.py) | Matching final feedback counts alone cannot demonstrate chronology. |
| C4 | LRU insertion could evict a valid way while another way was invalid. Compare with a finite associative reference and kill both victim and insertion mutants. [Replacement test](../simulator/tests/cache_events.cc) | Insertion policy is a separately identifiable architectural choice. |
| C5 | First touch included store allocation and fully forwarded loads. EOF left ownership unclassified. Count submitted, pending, resident and undelivered states directly. Check type of first touch and first data consumer separately. [Cutoff cases](../simulator/tests/check_cache_cutoff.py) · [Use-source controls](../simulator/tests/touch_sources.py) | Data consumption and useful feedback occur at different events. The paired cycle difference is a run-level observation. |
| C6 | W=20 admits starts at 19/20/40. Check the unit against LLC block size and account for shared grants. [Arbitration](../simulator/tests/issue_arbitration.py) · [Cache specification](../simulator/cache.md) | Modeled bandwidth uses aligned buckets. Continuous service, writeback pressure and finite simultaneous-fill ports remain idealized. |
| C7 / P4 | Allocation-dependent cache counters and lost host allocations. Check deterministic constructor state, heap perturbation, sanitized teardown and initialized output. [Cache diagnostics](../simulator/tests/check_cache.py) · [Historical memory diagnostics](../simulator/verification/README.md) | A host leak alone establishes no IPC effect. |

## Predictors, learning and retry

| ID | Failure and discriminating check | Interpretation |
|---|---|---|
| P1 | One pre-construction heap byte changes frozen RUNLTS observations. Public standalone candidate repairs cold and repeated reset in a hashed external source. [Evidence and adapter acceptance](runlts.md) | RUNLTS remains required, with a separate eligibility decision. |
| P2 | A private TAGE push consumed architectural randomness. An asynchronous adapter can also overwrite later architectural scratch. Interleave prediction, training, push and cancellation, then compare real state with observer off/on. [Historical failure](../../forensic/predictor/README.md) · [Measured asynchronous state streams and mutations](predictors.md) | Synchronous Task 3B tests cannot qualify a walk spanning cycles. |
| P3 | The ILP-limit wrong-path accumulator inherited heap bytes while the scored table used a different accumulator. Test both fields under differing fills. [Parser control](../../forensic/upstream/README.md) · [Shared checks](../simulator/shared.md) | Neither historical competition ranking nor winner follows from correcting this field. |
| P5 | Suppressing core penalties once skipped production of a checkpoint later consumed at execute. Test both encoded directions, taken-to-fall-through, delayed callbacks and repeated dynamic PCs. [Direction test](../simulator/tests/branch_direction.py) · [Predictor identity test](../predictors/tests/tage_contract.cc) | The core still predicts and trains when a conditional penalty is suppressed. |
| P6 | A 32-entry host-history ring lost a ready register behind pending writes. Compare age-tagged writeback, delayed older completion and per-query availability. [Operand/address test](../simulator/tests/components.py) · [Projection boundary](runlts.md) | A completed register and a causal projection have different provenance. |
| P7 | Actual truth trained confidence, BTB and tournament at fetch. Check lookup identity with intervening training, ordered resolution, retirement and the visibility of walk-private history. [Timed policy discriminator](evidence/predictor-policies.json.gz) · [Tournament](../predictors/tournament-oracle.md) | A true-history abstraction does not authorize premature table training. |
| I1–I2 | Cold address zero appeared recently prefetched. An expired enqueue continued suppressing submissions. Test address and owner zero and readmission after cancellation, then mutate the cancellation path. [B-Fetch stages and mutants](../simulator/tests/check_bfetch_pipeline.py) | Duplicate and capacity tests follow the cadence decision. |
| I3 | Global periodic sampling can starve a PC and aliasing can open another PC. Alternate owners and distinguish eligibility, enqueue, issue, recovery and subsequent ordinary permission. [Cadence and saturation reference](../simulator/tests/bfetch_policy.cc) | The rule does not provide per-PC service guarantees. |
| I4–I5 | Signed address extrapolation overflowed and absent EOF truth counted as wrong. Test modular arithmetic with a signed mutant and explicit unknown outcomes when context ends. [Address test](../simulator/tests/components.py) · [Truth semantics](../simulator/bfetch.md) | Modular 64-bit address arithmetic. Missing truth is an unknown outcome. |
| I6–I7 | Malformed parameters or a dropped probe tag could pass a successful run. Reject invalid configuration; remove only probe provenance or change only its owner. Require conservation and subsequent reopening for the actual load PC. [Driver/L1 mutation](../simulator/verification/probe_handoff.py) · [CLI tests](../../tests/check_retry_cli.py) | Correct cycles and exit status alone cannot establish attribution. |
| I8 | Four branches × three records × 11 addresses permits 132 candidates in one group, including three p64 selections at phase 63. [Port analysis](../../audit/hardware/grants.py) | Candidate generation has idealized throughput. No area, clock, power or physical-port claim follows. |

## Experimental validity

| ID | Discriminating control | Remaining scope |
|---|---|---|
| M1 | Check all 105 traces, fixed historical 16 and disjoint 89. Validate pair identity and declare the window and aggregation before execution. Reject incomplete pairs or selected-only headline. [Protocol](../campaign/methodology.md) · [Analysis tests](../campaign/tests/test_analysis.py) | The historical selection program and job-specific trace hashes remain unavailable. |
| M2 | Clean builds record the compiler argv; changing a header, archive or flags must relink. Authenticate the running ELF. Compare immutable pristine, original and integrated builds. [Lineage runner](compare_lineage.py) · [Incremental tests](../simulator/tests/incremental.py) | Evidence of a stale-link hazard cannot identify a specific stale historical job. |
| M3 | Bind trace/ELF/manifest, reject truncated or malformed inputs and incomplete reports, preserve failed attempts on restart and reject swapped equal-length traces. [Native source, schema and tests](native-interface.md) · [Runner cases](../campaign/tests/test_runner.py) | Fixture-based parser validation and real native conformance are separate checks. |
| M4 | Pair p0/p64 in one build, fixing core policy, lookahead, training, disambiguation and bandwidth. Include no-prefetch and stride controls; distinguish use, arrival and paired cycles. [Controls](../campaign/methodology.md) · [Forensic impact](../../forensic/experiments/impact.md) | Each predictor family has its own eligibility; secondary policies leave the primary population fixed. |
| M5 | Expand jobs and replay transferred worker inputs locally; test incorrect transfer and process failure. [Offline job tests](../campaign/tests/test_condor.py) · [Integrated release and campus procedures](campaign.md) | Real authorization, scheduler starts, permissions, resource headroom and transfer/restart remain campus checks. |

The Task 3D archive verifier requires the original source tree to match the audit outside its own directory. An execution at the pinned detached revision passed source identities, scheduler and operand records, cache and integration records, competition windows, predictor evidence, experiment evidence and 442 relative links. The predictor and operand archive checkers also pass in the merged tree.

~~~bash
s=$(mktemp -d)
git clone --shared --no-checkout . "$s/f"
git -C "$s/f" checkout --detach 129efc06c51f850f8d52c5d67d4b88dc4ad24e62
python3 "$s/f/forensic/verify.py"
python3 forensic/predictor/verify.py
python3 forensic/operands/check.py forensic/operands/raw
~~~

## Executions on the merged predictor milestone

At e79ed1169fbb019aec7ab3825aff6e40d9fe434a the same pristine forensic dependency chains produced 138 cycles in all three register placements and 12 for the independent control. This milestone used conservative disambiguation. Its no-prefetch/stride totals were 652,425/593,263 for INT and 527,032/526,128 for FP. These are diagnostic full-run counts before introduction of the primary memory policy and native measurement interface. [ELF, source, inputs and full reports](evidence/component/integrated-lineage.json.gz)

A fresh detached checkout of that revision ran the following commands. Compile flags, program output and mutant signatures appear in the linked receipts.

~~~bash
suite=remediation/simulator/tests
python3 "$suite/check_scheduler.py"
python3 "$suite/check_cache.py"
python3 "$suite/check_cache_cutoff.py"
python3 "$suite/components.py"
python3 remediation/simulator/verification/probe_handoff.py \
    e79ed1169fbb019aec7ab3825aff6e40d9fe434a /tmp/handoff.json.gz
~~~

| Suite | Measurements on the executing code |
|---|---|
| Scheduler | Clean and sanitized absolute-calendar differential passed; old growth/MASK failures separated, a consuming query and an inclusive expiry both failed at the intended assertion. [Receipt](evidence/component/scheduler.txt) |
| Cache and ownership | 65,536 individual requests across two insertion policies (64 seeds × 2 × 512 requests), with timestamp/owner/source/latency/replacement checks. Eight source mutants failed the expected behavioral assertions. ASan, UBSan and leak checks passed. [Receipt](evidence/component/cache.txt) |
| Independent cutoff inventory | Actual counters traversed lookup → pending → resident → feedback → delivered. Mixed normal/probe undelivered counts remained distinct. [Receipt](evidence/component/cutoff.txt) |
| Operands and address | 648 operand-placement/time cases, 130 64-bit MHT/address cases, late writeback and zero register. All three old fault classes were detected, including signed arithmetic under UBSan. [Receipt](evidence/component/components.txt) |
| Linked driver/L1 ownership | Pristine and dropped-origin each issued 116 prefetches and took 15,332 cycles. Dropping origin lost the one useful probe and failed conservation. Inverting only owner bit 22 preserved local totals' balance but prevented recovery of the real owner; issues fell to two and cycles rose to 18,496. [Builds, inputs and raw outputs](evidence/component/probe-handoff.json.gz) |


The five component and driver suites were rerun at the native implementation checkpoint 4ee7d2038ff7bd11155626c90ead6daa980652eb. Each passed its clean cases and detected the intended semantic mutations. The six independent cache cutoff inventories retained the same counts. The conservative legacy no-prefetch/stride totals and the original forensic dependency-chain results matched the previous predictor checkpoint. The compressed record contains every command, exit and output, plus the linked handoff builds, reports and complete lineage runs. [Native checkpoint regression record](evidence/component/native-boundaries.json.gz)


## Final architectural source

At 14b7ada58bd18cd1eb2dd4b59e6a0bf75218952a the original forensic A/B/C dependency chain and the independent negative control passed under both memory policies in clean, equal-hash executables. On FP the vector-sibling repair changed absolute timing in both no-prefetch and stride controls. Separate directed traces check whole-register dependencies, same-macro incoming values, post-index update, younger replacement, exact byte ownership and split result readiness. Field-level observations and raw full-trace reports accompany the comparisons. [Final side-by-side results and process identities](historical-comparison.md) · [Vector dependence and byte witnesses](evidence/vector-final.json.gz) · [Disambiguation and slice interpretation](memory-disambiguation.md)

## Release verification and one additional regression

The publication simulator at `87cf77515f15b5d6e60233d688e534cb81ee90fc` keeps the 14b7ada timing model. An independent run of the complete shared-CLI fixture found that opening a missing legacy gzip by filename could yield an empty successful text report. The igzstream constructor's stream state did not reliably distinguish an unopened underlying buffer. The release checks the buffer itself. The figure verifier also needed to select its three typed core events before unpacking them, because the integrated byte-source observer has a longer record. The native strict gzip path has its own independent stream verifier. The pre-fix failures and exact-release positive and negative controls are retained. [Before](evidence/pre-release-regressions.json.gz) · [After](evidence/release-regressions.json.gz)

| Release check | What was verified |
| --- | --- |
| Independent cycle oracle and extended trace fixtures | 84 core timing cases, eight directed store/EOF controls, 88 policy/byte tests, eight independently constructed forensic replays, 12 split-register readiness and ownership controls. Actual grants, AGEN, cache arrival/fill, completion and retirement were compared through the simulator CLI. [Regression transcript](evidence/release-regressions.json.gz) |
| Predictor under real intervening activity | All nine release ELF shadow stdout comparisons, including both bundled samples; all four supported history/training policy timing witnesses and two rejected combinations. Diagnostic full-state and event-stream comparisons remain tied to their separate instrumented builds. [Release shadow proof](evidence/shadow-publication.json) · [Policy events](evidence/predictor-policies-publication.json.gz) |
| Native strictness and actual configuration | Complete FP nonzero-warmup report, fresh-process repetition, twenty native rejection cases, and three deliberate component/parser mismatches. The mirrored-field mutant failed its targeted witness. [Producer/negative results](evidence/release-native-interface.json.gz) · [Readback](evidence/release-native-readback.txt) |
| Independent warmed count | Reconstruct 39 native measurements and all four boundary coordinates from an independently decoded trace and 12,539,769 passive INT event rows. The check rejects a timeliness swap that preserves report arithmetic. [Event recount](evidence/release-warm-event-recount.json.gz) |
| Runtime diagnostics | Fresh ASan/UBSan build executed two complete INT runs; Memcheck origin tracking on a 10,000-instruction FP prefix in two modes reported zero errors. Three allocator fills yielded identical native diagnostics within each mode. [Sanitizers](evidence/release-asan.json.gz) · [Origins](evidence/release-memcheck.json.gz) · [Allocator fills](evidence/release-perturb.json.gz) |
| Native campaign | 32 cells × two fresh acquisitions. Exact report bytes repeated, including effective configuration, balances and retirement counts. Independent release build, actual worker replay, timeout, restart and wrong-identity controls passed offline. [Complete matrix](evidence/release-bundled.json.gz) · [Transport evidence](evidence/release-transport.tar.gz) |

The release simulator subtree is `0031c5fe1c96873aca575393ecb7d6978712e0c2`. Evidence-only descendants preserve it. Full executable and trace identities, raw report bytes, effective settings, approval scope and commands are included in the respective receipts. [Reproduction commands](reproduce.md)
