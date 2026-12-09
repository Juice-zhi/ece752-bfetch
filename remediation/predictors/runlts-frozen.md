# Team RUNLTS v5 — no-go for predictor comparisons

In the frozen simulator, the first conditional prediction already consumes undefined history. A separate undefined allocation-policy counter changes training and eventually the direction returned to fetch. Both paths operate with B-Fetch off. The ELF has symbols and no matching DWARF or project predictor sources. The binary, object layout and independent public-source comparison identify likely member names. A new project executable and an architectural reset specification still require the exact adapted source. [Pinned frozen executable](https://github.com/Aidan-Liaw/ece752-bfetch/blob/0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb/bin/cbp_runlts_v5) · [Pinned historical design notes](https://github.com/Aidan-Liaw/ece752-bfetch/blob/0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb/docs/bfetch_design.md#L64-L75)

## Allocation, construction and independently observed accesses

CBP2025_RUNLTS::setup calls scalar operator new at ELF offset `0x51d50` for `0x61a8` (25,000) bytes. The allocation holds a shared-pointer control block followed by the predictor at allocation+16. At `0x5259e` setup publishes the predictor pointer from R13, with RBX still pointing to the original allocation. A 12,344-byte history starts at predictor+8. The code initializes many individual fields and structures. Immediately before publication, Memcheck's complete validity bitmap contains 12,188 undefined bytes. These include storage overwritten before use and possible padding. The bitmap alone gives no count of faulty predictor inputs. Three byte ranges have stronger evidence. [Raw GDB, complete 25,000-byte validity bitmap and Memcheck logs](evidence/frozen/states.json.gz)

| Allocation range, start inclusive | Width | At publication | Independent path to a consumer |
|---|---:|---|---|
| 16–19 | 4 B | All bits undefined. Following 4 bytes defined and equal to 4. | Hardware watch on byte 17 from the return of operator new. First access is a 32-bit load at `0x5063a` in architectural update. Signed compare at `0x50647` tests against twice the neighboring word. |
| 9952–9959 | 8 B | All bits undefined | History+0x26c8 read at `0x4e8d6` drives path GEHL indexing. Memcheck identifies conditional index checks and table access at `0x4ea00/0x4e983/0x4e989`. |
| 12264–12327 | 8 × 8 B | All bits undefined. Following 8-byte stack pointer defined and zero. | History+0x2fd0 indexed by stack position drives the call-stack GEHL. Memcheck reports undefined index use, including `0x4f43b/0x4f441`. |

The pinned public source mirror has a first `int NewlyDecay` without an initializer, adjacent `NewlyUseful = 4`, and exactly the two-times comparison above. Its history constructor and initialization omit the forward-taken path history `fphist` and the call-stack histories `C_hist[8]`. The public history field offsets, dimensions, operands, component names, and use in training agree with these three binary ranges. The public predictor's shared allocation (12,656 bytes on x86-64 GCC 14) plus one more public history (12,344 bytes) equals the frozen allocation size exactly. This supports common ancestry of the three omissions. Matching offsets cannot establish identity of the modified source or exhaust its defects. [Public class and initialization](https://github.com/nice-mee/ECE511-Proj-Agent-BP-Design/blob/79bd662e0387783028ec24fa4f4ea164f3a2d998/components/sub44/my_cond_branch_predictor.cc#L877-L975) · [History layout](https://github.com/nice-mee/ECE511-Proj-Agent-BP-Design/blob/79bd662e0387783028ec24fa4f4ea164f3a2d998/components/sub44/my_cond_branch_predictor.cc#L718-L757) · [Public allocation policy](https://github.com/nice-mee/ECE511-Proj-Agent-BP-Design/blob/79bd662e0387783028ec24fa4f4ea164f3a2d998/components/sub44/my_cond_branch_predictor.cc#L1371-L1400)

## Event-level interventions

The first 10,000 complete encoded FP instructions contain 1,151 dynamic conditional branches. Each run below uses the same frozen binary, stride off, perfect fetch timing and B-Fetch off. The existing interposer zeroes just the matched allocation before construction, then sets the specified range to byte 0x01. The control initializes the range of length zero. Every process reports one match. GDB reads the return from architectural prediction, the statistical-corrector sum, two history values and the global seed. It also reads operands of the signed comparison in training. Keys encode `(seq_no << 4) | piece`. These are observed host events. The frozen binary supplies no modeled cycle for this comparison. [Reproduction script](tests/frozen_debug.sh) · [Breakpoints and fields](tests/frozen_state.gdb)

| Perturbed bytes | First observed effect versus zero control | Effect over the complete prefix |
|---|---|---|
| Only byte 17 | Resolve, key 3184, PC 0x4014bc. Word 0 → 256 changes `word > 8` from false to true. First fetch disagreement at conditional #302, key 52368, PC 0x449cc8. Sum +384 → −52 and direction taken → fall-through. | Five different fetch directions, 182 different sums, 827 different seed samples. The two sampled architectural histories match at all 1,151 fetches. |
| 8-byte forward-path range | Fetch #1, PC 0x8000031c. Sum −332 → −328. | One different sum. All directions and sampled seeds match. |
| 64-byte call-history range | Same first fetch. Sum −332 → −316. | Eight different sums. All directions and sampled seeds match. |

The seed first differs for the byte-17 intervention at fetch #325. The update comparison already diverged before the seed difference. Equal directions in the path and call-history controls conceal a different internal decision sum. The simulator's B-Fetch direction confidence counters also depend on branch results and can change walk depth. A distinct impact on an architectural confidence field would require a matching field-level trace. [Full per-event observations](evidence/frozen/states.json.gz)

```mermaid
sequenceDiagram
    participant S as Setup
    participant F as Fetch
    participant U as Resolve and train
    S->>F: Publish predictor object
    F->>F: Snapshot branch history
    F->>F: First conditional reads both SC histories
    F->>U: Resolve with saved history
    U->>U: Key 3184 tests 0 or 256 against 8
    U->>F: Key 52368 changes direction
    F->>F: Conditional 325 has a different seed
```

[Rendered event sequence](evidence/frozen/transitions.svg)

Uncontrolled Memcheck with allocation origins gives 884 errors / 51 contexts with B-Fetch off and 1,837 / 156 with core lookahead. At a second debugger stop immediately before object publication, we changed *only validity metadata* on the three ranges (4 + 8 + 64 = 76 bytes) and continued, preserving every payload byte. This intervention tests whether these undefined inputs account for the exercised predictor-origin diagnostics. The complete off and core stdout match their respective ordinary Memcheck runs. The treated runs still report 43 errors / 15 contexts off and 468 / 130 with core lookahead. Their undefined-value origins belong to other allocations. The ordinary runs have 36 and 42 displayed contexts, respectively, with origin in the predictor setup allocation. Looking only for the word “setup” in a stack misclassifies stdout buffer allocation during setup as an undefined-value origin. The operation confers no reset semantics. [Validity experiment](tests/frozen_vbits.sh) · [Complete diagnostics](evidence/frozen/states.json.gz)

## Full-process repeatability and prefetch effects

The test launches 23 separate Linux processes on the complete bundled FP trace (997,741 instructions), including ordinary heap allocation, global glibc perturbations 85/170 and the controlled object intervention. Two complete byte-for-byte stdout reports in the historical archive are independently reproduced at period 0. A third report follows from changing only byte 17. Perfect-core `-b` suppresses fetch misprediction penalties while RUNLTS still predicts and trains. Changes to actual prefetch traffic can still reach cache timing. All measured counts below are full-run totals. [Raw stdout, stderr, hashes and exact argument vectors](evidence/frozen/reports.json.gz) · [Historical reports](https://github.com/Aidan-Liaw/ece752-bfetch/blob/0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb/results/retry_sample/frozen-runlts.jsonl.gz)

| Full FP configuration | Initialization | Conditional misses | Walks | B-Fetch issues | Cycles |
|---|---|---:|---:|---:|---:|
| Perfect, core p0 | zeros | 1,080 | 26,293 | 23,457 | 156,580 |
| Same | 0x01 | 1,106 | 26,109 | 18,553 | 156,580 |
| Same | only byte 17 | 1,107 | 26,081 | 18,445 | 156,580 |
| Perfect, B-Fetch off | zeros / 0x01 | 1,081 / 1,105 | — | — | 156,854 / 156,854 |
| Perfect, core p64, aligned bandwidth window 20 | zeros / 0x01 | 1,068 / 1,124 | 26,306 / 26,037 | 22,489 / 20,509 | 158,056 / 158,137 |
| Realistic fetch penalties, B-Fetch off | zeros / 0x01 | 1,068 / 1,096 | — | — | 195,185 / 196,421 |

A separate 18-process, 10k FP prefix crossover compared host glibc 2.41 and jemalloc 5.3.0 (junk filling off/on), with each combination run twice. Without a matched-size fill the two glibc trials gave 52 misses and 387 issues; both jemalloc policies gave 55 and 375. On *either* allocator, the targeted 0x00/0x01 fills gave 55/52 misses and 375/387 issues. All took 9,026 cycles. Selecting a different allocator can conceal the defect behind another reproducible family. [Full allocator reports](evidence/frozen/allocators.json.gz) · [Crossover runner](tests/frozen_allocators.py)

Four unfilled full FP launches observed the 1,080-miss family three times and the 1,106-miss family once. Both perturbed process heaps produced one of those same *predictor* outcomes; independent simulator counters can still differ. The realistic-core, B-Fetch-off controls demonstrate an additional 1,236 cycles for uniform 0x01 on this input.

The frozen ELF compiler note identifies GCC 12.2.0 (Debian 12.2.0-14+deb12u1). It does not encode a recoverable build command here. Changing the compiler or optimization of the missing source is blocked. Published notes describe mixed results from historical builds; their flags are not an independent intervention. The controlled runs vary allocator state with a fixed executable; the public-source build exercises toolchain sensitivity separately. Old cache/printing statistics also read undefined data when the entire process heap is perturbed. The complete raw files retain these outcomes. [Historical build observations](https://github.com/Aidan-Liaw/ece752-bfetch/blob/0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb/docs/bfetch_design.md#L73-L75)

## Lookahead scope and hardware interpretation

The frozen adapter has `lookahead_begin/predict/push/set_reg`, architectural train, history-update and decode/execute notification symbols. Its begin at `0x51780` copies 0x3038 history bytes from object+8 to object+0x3160 and writes 65 register values in the copied history from the modeled register state (−1 sentinel for unavailable values). Lookahead prediction calls the same `predict_using_given_hist` as fetch, with the same predictor receiver and private history argument. This routine writes shared prediction scratch, e.g. per-bank index/tag arrays at object+0x3090 and +0x30f0. Architectural update recomputes a prediction on the saved branch history (`0x502f0`) before SC training. That recomputation can hide scratch changes in a behavior comparison. One member history in this ELF supports one active walk at a time. A full state digest or reentrant ownership guarantee for the modified project implementation requires its source. [Old adapter contract](https://github.com/Aidan-Liaw/ece752-bfetch/blob/0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb/cbp2025/lib/core_lookahead.h)

In a separate zero-controlled 10k FP oracle experiment, toggling shadow 0/1/2 gave identical 1,151 fetch-event records and 43 sampled training comparisons, 559 issued prefetches and 9,026 cycles. The full reports differ only in nine shadow diagnostic lines. Shadow 1 and 2 each scored 3,276 conditional encounters across depths 0–31. Mode 2 injects trace-truth register writes into the observer and is an oracle diagnostic. This bounded negative result covers the sampled fields, input and chosen initialization. The full projection, persistent-state immutability, and hardware input timing remain unverified for team RUNLTS. [Raw GDB runs including all three full simulator prefix reports](evidence/frozen/states.json.gz)

An implementation must provide a defined initial history or explicit validity bits and default contributions, and a specified initial throttling state. The publication bitmap describes host bytes; a hardware design can use logical widths, selective reset, or valid bits with defined readout. A private history needs storage or undo/overlay capacity per concurrent walk, register availability/value snapshots, independent lookup temporaries and a read/training ordering rule. The printed predictor storage total and 12,344-byte host memcpy do not establish ports, latency, area, or a physical reset mechanism.

## Integration and acceptance

1. Obtain the exact team adapter and predictor sources under their applicable license. The Makefile requires `predictors/runlts/{cond_branch_predictor_interface.cc,my_cond_branch_predictor.cc,my_cond_branch_predictor.h}` plus their included files. Record license, revision/file hashes, original clean build command, toolchain flags, ELF and input hashes. Build separately at the immutable start and patched simulator. The imports contain the executable but no team predictor directory; `make -C cbp2025 -n cbp_runlts` at the start stops on the missing adapter object. [Pinned Makefile](https://github.com/Aidan-Liaw/ece752-bfetch/blob/0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb/cbp2025/Makefile#L53-L61)
2. Map actual class/field offsets with debug symbols. Specify cold and repeated setup for all history words, folded compressors, call stack and pointer, register validity, allocation counters, thresholds, seeds, tables, checkpoint map, private walk ownership and scratch. Empty history is a design-grounded candidate for path/call histories. Obtain a documented cold value or declare and evaluate a new versioned policy for the training counter. Preserve the documented neighboring initializer pending design review. Verify source-to-object correspondence and reconstruct the original failure before any fix.
3. Implement member-wise construction/reset and deterministic table/container ownership. Build a corrected source with at least two compilers/optimization levels. Exercise predict, spec_update/recover, execute/resolve/train and reset; compare component digests and per-key traces. Use allocator perturbations, no simulator preload and fresh-process/same-process runs. Repeat Memcheck for off/core and both shadow modes and UBSan/ASan with bounds and lifetime checks. Account separately for Task 3A simulator reporting issues.
4. Provide lookahead context begin, predicted direction, private push, optional projected register values and destruction under the current integration contract. Test two active contexts, destroyed/restarted walks and pending architectural checkpoints. For shadow-only toggles require matching architectural history, PRNG, training tables, metadata and decision streams. For enabled prefetch runs compare event-ordered inputs first and attribute timing changes to actual requests. Charge independent contexts and lookup ports in any hardware claim.
5. Rebuild under identical project source for both comparator arms. Verify full bundled FP/INT reports, ordinary and pressured heaps, perfect/realistic pipeline cores, score-only and live walks before using team RUNLTS in an integrated ranking. Preserve discrepancies as evidence. The old binary's full-report families are forensic witnesses; matching either family is not an acceptance threshold.


## Reproduce

Use Linux x86-64, Python 3, GCC with C++17, GDB with hardware watchpoints, Valgrind with Memcheck and vgdb, the matching glibc loader debug symbols, and libjemalloc for the allocator crossover. Run from the repository root. Commands below operate on temporary copies and a scratch directory. Both state experiments pin the exact frozen ELF before using offsets.

```bash
p=remediation/predictors
scratch=$(mktemp -d)
python3 "$p/tests/frozen_reports.py" --collect "$scratch/reports.json.gz"
python3 "$p/tests/frozen_allocators.py" --library /lib/x86_64-linux-gnu/libjemalloc.so.2 "$scratch/allocators.json.gz"
bash "$p/tests/frozen_debug.sh" "$scratch/debug"
bash "$p/tests/frozen_vbits.sh" "$scratch/debug" "$scratch/validity"
python3 "$p/tests/frozen_check_states.py" "$scratch/states.json.gz" --collect "$scratch/debug" "$scratch/validity"

# Offline verification of committed reports and transitions
python3 "$p/tests/frozen_reports.py" --verify "$p/evidence/frozen/reports.json.gz"
python3 "$p/tests/frozen_allocators.py" "$p/evidence/frozen/allocators.json.gz"
python3 "$p/tests/frozen_check_states.py" "$p/evidence/frozen/states.json.gz"
```

The prefix SHA-256 here is `e83ee9208c45853af3a4d9641105ff69ded5ab8dad5459bbeacbbefbeeeb48cf`. The frozen ELF SHA-256 is `a2586fbf6da34759d408a03d2a2da22ea490987aa13e919f229447d5ed892378`, build ID `fa2f159c806d6a223a0f1491093bb90d987e3970`. The complete input SHA-256 is `2bb41fdbd05e67c4f2cc40edfab9a963d2d1c101b4492e7771bb5cc085d2ce2c`. No random seed override was supplied. GDB's watchpoint observes the first access from construction through training; `PRED` records the direction returned by the internal scorer before the adapter finishes checkpoint metadata. The adapter forwards this same Boolean to fetch.

This environment used Debian Valgrind 3.24.0-3, its 2.41-12+deb13u5 glibc/debug pair for Memcheck, and GDB 16.3-1 extracted in scratch. For a private runtime, set `VALGRIND`, `VGDB` and `GDB` to the respective executables, `VALGRIND_LIB` to its `usr/libexec/valgrind`, `AUDIT_LOADER` to the matching private ld-linux, and `AUDIT_LIBRARY_PATH` and `GDB_LIBRARY_PATH` to the private runtime library directory. Put the matching loader build-ID debug file in an adjacent `.debug/` under the basename printed in the loader's `.gnu_debuglink` section. The debug script clears the inferior's `LD_LIBRARY_PATH` before the ordinary GDB runs. The vgdb comparison uses the same private tools, breakpoint and 25,000-byte read in both arms. Its untreated run permits the ordinary undefined inputs to propagate. [Private tool package hashes](evidence/frozen/toolchain.txt)

The rendered Mermaid sequence was checked against the GDB records and the checkpoint copy before the architectural scoring call at ELF offsets 0x52859 and 0x528ef. A first SVG preview clipped a label and lost strokes in Inkscape. The published SVG uses shorter labels, literal colors and an expanded viewport. An 840-pixel raster inspection confirmed readable labels and arrow direction.
