# Predictor correctness and reproducibility

**The repaired TAGE-SC-L, tournament and oracle interfaces pass their component correctness gates. Integrated predictor rankings remain a no-go.** On the starting simulator, merely observing TAGE changed a full FP run by 138 cycles. On the repaired simulator, all 16 paired observer comparisons preserved the architectural event stream, sampled state and every common report line. Frozen RUNLTS reads undefined state in ordinary architectural prediction and training, including with B-Fetch disabled.

## Decisions

| Implementation or experiment | Decision and boundary |
|---|---|
| Bundled conditional TAGE-SC-L | **Go** for deterministic single-architecture simulation, private walks, observation and loop recovery under CBP's callbacks. The trace supplies the actual direction and dynamic successor to the architectural history update. Missing static targets on not-taken branches prevent faithful IMLI loop-exit detection. |
| Tournament | **Go** for the commit-trained design. Walks start from committed history and forward private history by LHT index. Saved lookup metadata determines which counters train. Retirement lag is an intentional design choice. |
| Oracle | **Go** as a trace-informed diagnostic and ideal direction/target comparator. Changing shadow mode preserves the measured architectural state. Mode 2 also supplies true register writes to the observer. Realizable prediction and throughput require independent evidence. |
| Original public RUNLTS | **No-go as released.** Three source omissions make cold behavior allocator-dependent. Repeated setup retains training and register state. A private instance-owned source correction passes the tested cold and repeated-reset lifecycle on both compilers. Register aging, upstream perfect-core handling and team integration have separate unresolved requirements. |
| Team-modified RUNLTS | **No-go.** A watchpoint, origin tracking, selective initialization and public source-layout comparison localize the defect in frozen v5. The team's source, lookahead implementation and exact build inputs are still missing. |
| Integrated comparative predictor experiments | **No-go** for performance ranking, including an oracle-only pilot. Task 3A still owns shared cache, scheduling, report initialization and modeled time ordering. The corrected predictors also define new baselines. |

[Two-slide briefing (PDF)](briefing.pdf) · [Conditional TAGE inventory and reset](tage.md) · [Tournament and oracle contracts](tournament-oracle.md) · [Integrated comparisons](integration.md) · [Public RUNLTS](runlts-public/README.md) · [Frozen predictor and integration procedure](runlts-frozen.md)

## What changed the decision

* **TAGE had two routes for a walk to affect fetch.** Lookup overwrote indices, votes and confidence scratch. A valid loop hit could draw from the architectural PRNG even with table allocation disabled. Each walk now owns its scratch, history, loop image and continuing seed. A separate recovery fix uses the direction installed at fetch and replays younger surviving loop transitions. Forced seed leakage and scratch overwrite each fail an independent regression. [Corrective diff](https://github.com/Aidan-Liaw/ece752-bfetch/commit/86ff3c88832c9e6964b3b9f409efc03a098c1ef3) · [Directed tests and negative controls](evidence/tage/README.md)
* **The phased loop separates observation from prefetch traffic.** With zero data accesses, scoring changed original conditional misses from 130 to 136 out of 5,020. The repaired arms each had 138 misses. Across 15,341 ordered architectural events they also matched in rolling event digests and all four complete state samples. With realistic penalties on the full FP sample, the original observer changed 196,518 cycles to 196,656. Both repaired oracle arms took 196,332 cycles, incurred 1,155 misses and issued 11,618 requests. Each test toggles scoring within the same build. [Full reports and state](evidence/integration/) · [Disabled and enabled controls](integration.md)
* **Tournament had a prediction error hidden by aggregate checks.** Two PCs 4,096 bytes apart shared an LHT entry, but the old speculative overlay indexed them by full PC. In the directed case, the second candidate changed from address 376,832 to 327,936 with identical generation timestamp 103. The repaired BTB distinguishes PC zero from an invalid entry. Branch direction now comes from the encoded bit, including a taken branch to PC+4. [Corrective diff](https://github.com/Aidan-Liaw/ece752-bfetch/commit/44022f31e499a1207d45629e25128a49e902f032) · [State and queue tuples](evidence/tournament/)
* **Frozen RUNLTS has several undefined inputs.** A single preconstruction byte changes the first observed allocation-policy comparison from 0 versus 8 to 256 versus 8. The first differing fetch direction occurs at conditional 302. Two other regions change the first statistical-corrector sum. Marking just three ranges defined in Memcheck removes every observed predictor-allocation-origin context on both 10k FP paths while preserving payload bytes. Both historical full stdout families and a third one-byte outcome were reproduced. [Frozen traces and controls](runlts-frozen.md)
* **The public source independently exhibits the omissions.** All three competition source files and the workshop paper match independent archive-member hashes. The public members are `NewlyDecay`, `active_hist.fphist` and `active_hist.C_hist`. A three-field correction removed the full FP split of 1,075 versus 1,125 conditional misses. Empty histories follow the feature definitions. Zero for the allocation-decay count is a proposed prior for a counter of observed events. The paper leaves that prior unspecified. [Source, design and experiments](runlts-public/README.md)

## Architectural ownership and timing

The simulator runs a walk synchronously before calling the architectural predictor for the branch that launched it. The walk consults live trained tables. The TAGE adapter supports one active walk and replaces its private state on each begin. The lower-level context type supports interleaved private walks. Register refresh is a no-op for TAGE. Tournament reads shared PHTs and writes only its private local/global prediction history during a walk.

![TAGE ownership and training](figures/tage-ownership.svg)

For branch sequence 566 the host visits a decode hook stamped 397 before the fetch hook stamped 395. The original seed changes inside the decode hook. In the candidate, the seed survives observation and later advances during architectural execution. Conditional resolution is stamped 406. These stamps come from the instrumented call arguments. A model that lets a walk span real cycles must define when each lookup samples a table, when intervening updates become visible, and how to order same-cycle reads and writes. [Recorded hook values](evidence/review/callback-timing.txt) · [Reproducer](tests/callback_timing.py)

![Callback timestamps and architectural seed](figures/timing.svg)

A core-driven walk can issue real requests. Comparing it to B-Fetch off changes traffic, which can legitimately change execution timing, training order and later predictions. The regression brackets the synchronous walk and checks the seed at every decode boundary, plus periodic complete state snapshots. The oracle comparison holds the driving path fixed while toggling scoring. The synthetic no-memory input removes the traffic route altogether. [Core walk](figures/core-walk.svg) · [Oracle shadow sequence](figures/shadow.svg) · [Loop recovery](figures/tage-recovery.svg) · [Tournament forwarding](figures/tournament.svg) · [Frozen RUNLTS transitions](evidence/frozen/transitions.svg)

## Interfaces for integration

| Boundary | Contract |
|---|---|
| TAGE context | `lookahead_begin/predict/push` take `TageLookahead&`. Begin copies the active history and seed and resets private scratch. A conditional push follows lookup of that PC in the same context and may choose a different edge. The public `CoreLookahead` virtual signatures are preserved. |
| Pipeline direction | `bp_t::predict` receives the encoded taken bit. Scoring, history update, execute and retire must agree on the installed prediction, including the effective direction if optional misprediction correction is enabled. |
| B-Fetch training | Remove `on_branch_fetch(record, correct)`. Decode saves lookup metadata. Ordered retirement now passes the recorded vote to `on_commit(pc, execute_info, pred_taken)`. Only retirement makes true direction and target visible to learned B-Fetch tables. A separate count records conditionals pending retirement at EOF. |
| Architectural history | CBP passes actual direction and dynamic successor immediately after prediction on a correct-path trace. A frontend fetching wrong-path instructions needs squash identities, a recovery rule, target availability and timed lookup/update ordering. |
| Build | `make -C cbp2025 cbp` rebuilds the TAGE adapter on a header edit and relinks on library changes. Availability of `cbp_runlts` depends on the missing team sources. A two-marker test checks the running executable. |

The shared simulator edits are limited to the direction/retirement handoffs and the taken-branch assertion. The trace debug printer also uses the explicit direction. Keep these edits when merging scheduler or event-order changes. The raw reports still expose the allocator-dependent `CycWP` field. Perfect indirect prediction is hardwired in the supported CLI. The source-only alternative ITTAGE class has a separate ring reset defect and signed-shift diagnostics. [Pipeline diff](https://github.com/Aidan-Liaw/ece752-bfetch/commit/44022f31e499a1207d45629e25128a49e902f032) · [Build and type-name diff](https://github.com/Aidan-Liaw/ece752-bfetch/commit/477b6634eec531d5b67a62e2cc03e4f53daeb7cb) · [Task 3A dependencies](../../audit/README.md)

## Hardware and reset implications

Each independent TAGE walk needs its own history lineage, writable folds, loop state, lookup scratch and random stream. The software copies these structures and retains loop before-images for recovery. A physical implementation must account for checkpoint capacity, table read ports, resolution writes, replay latency and arbitration. Tournament's logical counters and histories total 6.125 KiB. A private 64-write local overlay can use 10 index bits and 11 history bits per write, plus occupancy, search and forwarding. Fresh-register delivery to a RUNLTS observer carries a cost absent from the oracle timing. Each predictor report documents the logical resets that precede the first read. [TAGE bytes and replay bounds](tage.md) · [Tournament state widths](tournament-oracle.md) · [RUNLTS source-integration gates](runlts-frozen.md)

## Reproduction

Run from the repository root. The predictor-specific reports give the full build matrix, compiler flags, allocator/debugger commands, ELF and input hashes, and raw outputs. The tests use bundled traces or named synthetic inputs. This work ran no campus jobs or architectural performance campaign.

```bash
p=remediation/predictors
s=$(mktemp -d)
python3 "$p/tests/verify_evidence.py"
make -C cbp2025 clean
make -C cbp2025 -j2 cbp
python3 "$p/tests/tage_verify.py" --memcheck --record "$s/tage.json.gz"
bash "$p/tests/tage_contract.sh"
g++ -std=c++17 -O2 -Icbp2025 "$p/tests/tage_folds.cc" -o "$s/folds"
"$s/folds"
bash "$p/tests/tournament.sh" "$s/tournament"
python3 "$p/tests/incremental.py" "$s/incremental"
```

[Integration matrix and instrumentation](integration.md) · [Public RUNLTS source builds](runlts-public/README.md) · [Frozen ELF debug commands](runlts-frozen.md) · [Figure reproduction](figures/README.md) · [Independent compiler and rebuild checks](evidence/review/README.md) · [Checkout provenance](evidence/review/workspace.txt)
