# C2 · Store lookup timestamp

**Directly verified, high.** Upstream documents “A store searches the L1$ at commit.” Inside `uarchsim_t::step`, lines 636–647 call `L1.access(exec_cycle,true,inst->addr)` under write allocation. Line 675 records the current instruction's modeled retirement as the maximum of its execution completion and its older window neighbor's retirement. These times differ whenever an older operation prevents retirement. `SQ[byte].exec_cycle` determines when forwarded bytes can be used. `SQ[byte].ret_cycle` retains those bytes until the later of cache data availability and older retirement; this is a forwarding/buffering deadline distinct from the store's window retirement. Passing `true` uses the cache API's read/write argument, which does not distinguish store service in the cache. [Upstream code](https://github.com/ramisheikh/cbp2025/blob/607496629452740887dc1b90a46834cc90dda1e0/lib/uarchsim.cc#L635-L678) · [Printed specification](https://github.com/ramisheikh/cbp2025/blob/607496629452740887dc1b90a46834cc90dda1e0/lib/uarchsim.cc#L870-L878) · [Documented sample output](https://github.com/ramisheikh/cbp2025/blob/607496629452740887dc1b90a46834cc90dda1e0/README.md)

The earliest verified public CVP revision already contains both statements. The exact private origin is unknown. The contradiction is inherited by CBP and by project import, baseline and retry. No last verified unaffected version was found. Perfect data cache or disabled write allocation bypass this lookup. A store that retires at execution satisfies both timestamps. Early request of ownership could be a valid alternative architecture, but the printed contract explicitly promises a search at commit. The code and text alone cannot establish which behavior the original designers preferred. [CVP code](https://github.com/eric-rotenberg/CVP/blob/d4cab874081139cf49a1862f59bd7610658bda55/lib/uarchsim.cc#L221-L249) · [CVP description](https://github.com/eric-rotenberg/CVP/blob/d4cab874081139cf49a1862f59bd7610658bda55/lib/uarchsim.cc#L337-L344) · [Integrated path](https://github.com/Aidan-Liaw/ece752-bfetch/blob/0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb/cbp2025/lib/uarchsim.cc#L685-L696)

## Directed chain

The generated five-record `ordered` case is realizable with A64 instructions: set X1 to 0x20000, set X2 to 7, load X3 from [X1] with result 4104, store X2 at [X1,#4096], load X4 from [X1,X3]. Both memory offsets fit their addressing modes; all accesses are eight-byte aligned. The trace supplies architectural values and dependencies, with fetch I-cache disabled to expose the cycles. Cold caches, default search latencies 3+12+50, memory 150, unlimited memory bandwidth and eight LD/ST lanes apply. The two loads touch addresses 131072 and 135176; the store touches 135168. The last load needs different bytes of the same line as the store.

| Event | Stock store search | Search stamped at recorded retirement |
|---|---:|---:|
| Older load accesses L1, data ready | 12, 227 | 12, 227 |
| Store executes, in-order retirement | 12, 227 | 12, 227 |
| Store search, computed line availability | **12**, 227 | **227**, 442 |
| Last load accesses L1 after X3 ready | 228 | 228 |
| Last load can consume cache bytes | 231 | 442 |
| Total cycles, 5 instructions | 231 | 442 |

At access 228 the store allocation has issued in both arms. Search ends at 231. The unmodified pending-tag rule waits until max(231,442) in the retire-stamped arm. No older unavailable allocation is consulted by the final load in this case. In the additional independent-address variant, a load at 12 consults the later host-installed store tag even when the changed store request time is 227; this shows why changing the timestamp alone cannot correct global cache causality. A same-bytes, fully forwarded control returns 227 total cycles in both arms despite different cache data-ready times. Replacing the older miss with a move makes the store execute and retire at 12; the two reports become byte-identical. [Generated inputs and raw observations](evidence/single-store.json) · [Trace writer](single-store.py)

## Bundled traces under upstream defaults

| Trace | Stock store searches before window retirement / total | First store discrepancy, seq and timestamps | Full cycles, stock → retire | Conditional misses | MPKI | CycWPPKI |
|---|---:|---|---|---|---|---|
| INT | 201,647 / 210,858 | 165, 3,294 → 3,508 | 338,411 → 338,044 | 264 → 261 | .2647 → .2617 | 34.3978 → 32.9991 |
| FP | 153,026 / 164,773 | 182, 2,601 → 2,821 | 192,691 → 194,375 | 1,145 → 1,164 | 1.1476 → 1.1666 | 61.5440 → 63.7891 |

All default observer reports match the corresponding unmodified simulator stdout. The one-argument intervention changes ordinary cache callers only for write-allocating stores. A second test executes both timestamp policies in the **same ELF**, checks against the first arms' stdout, and then bypasses the store cache lookup using perfect data cache. Each bypass comparison matches byte-for-byte. [Exact builds and request counts](evidence/store.json) · [Same-ELF controls](evidence/store-control.json) · [Dynamic source edit](store.py)

On INT, store 165's line availability changes from 3,509 to 3,723. The first distinct logged load result concerns sequence 1602. Its L1 request and available times are 32,226/32,229 versus 32,224/32,227. The first conditional branch with a different prediction timestamp is sequence 3270, with unchanged direction. At sequence 6471/PC 3902036, the trace outcome is taken. The predictor returns not taken at 60,432 in the execution-stamped run and taken at 60,428 in the retirement-stamped run. In total **13 direction predictions differ**, with a net decrease of three misses. The variable changed across these two processes is the store timestamp policy; the per-branch table entry, allocation, history or update interaction causing this particular direction flip was not isolated. These observations do not identify store 165 alone as its cause. [First differing raw rows, binary and complete-stream digests](evidence/store-path.json) · [Observer](store-path.py) · [Prediction and miss counter](https://github.com/ramisheikh/cbp2025/blob/607496629452740887dc1b90a46834cc90dda1e0/lib/bp.cc#L80-L115) · [Store control path](figures/store.svg)

The measured changes include direction predictions, not just cache traffic. Both samples are shorter than a single official 1M epoch, and the reported short-sample 50% and 25M rows cover the whole input. The competition training parser reads these reported rows. The actual competition evaluation inputs and ranking were not tested. Treat these results as sensitivity of actual scoring-related observables in the distributed simulator to the documented choice of store time. The host still mutates tags, replacement and SQ state in instruction-processing order. A hardware-correct IPC and the effects of generic cache reordering remain unestablished.


### Competition parser and measurement boundary

A further run used the unmodified upstream training parser on all four original logs, then on both policies with the epoch length set to the integer floor of half each trace length. This latter option makes the 50Perc field contain the actual last 498,651 INT or 498,871 FP instructions for these odd sample lengths. The trace bytes, reference predictor, store toggle and architectural settings were identical. The full-run counts reproduced the default arms.

| Exact suffix only | Conditional misses, exec → retire | Official parser 50PercMPKI | Official parser 50PercCycWPPKI |
|---|---:|---|---|
| INT | 20 → 20 | 0.0401 → 0.0401 | 11.8740 → 11.8740 |
| FP | 494 → 512 | 0.9902 → 1.0263 | 56.2470 → 58.9491 |

On INT both score fields are unchanged for this suffix even though predictions differ over the full input. On FP both remain sensitive. Winners, final scores and the direction of a corpus-wide change remain unestablished. [Parser receipt](evidence/store-scoring.json) · [Input, model and parser commands](store-scoring.py) · [Official epoch and aggregation analysis](../upstream/README.md)

**Earlier v5 binary.** The 2018 CVP v5 distribution in the cited May mirror says v5 added store write allocation to address a forwarding artifact, and its printed configuration promises a store L1 search at commit. On a five-instruction uncompressed CVP-format trace the original library calls L1 with the older load at cycle 2, ready 226. It calls L1 for the younger store at cycle 2, before that older load can retire. Its later dependent load at 227 sees the store line ready, returns 229 and needs different bytes. This bounds the contradictory behavior by the preserved v5 artifact. Earliest available source for the paired statements remains d4cab874. V5's changelog does not identify the exact edit or prove how v4 handled the path. [Public v5 README](https://github.com/rileytuttle/valuePrediction/blob/88ca12c6df04ce46935f4718384b6ba59135aa8a/cvp1_sim_v5_noboost/README) · [Clean stdout, raw calls, archive identity](evidence/cvp-v5.json)
