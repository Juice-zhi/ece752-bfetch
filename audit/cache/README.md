# Cache ownership, observation time and resource tests

Source locations refer to evidence revision `2e66acc`. The directed tests in `cache_cases.cc` use the production cache and memory scheduler directly. The native trace experiment uses a temporary build with read-only observation hooks. Both are fresh audit experiments.

## Directed observations

| Production behavior | Observation | Consequence |
|---|---|---|
| Cache calls execute in host order. A miss installs its tag, owner and future availability immediately. `cache.cc:94–127,138–166` | The same two timestamped operations produced different results. Calling demand@100 first produced a demand completion at 251 and classified probe@5 as redundant. Calling probe@5 first produced a demand completion at 156 and positive feedback. Reversing the producer/consumer timestamps lets demand@10 credit a probe issued at 90. | The approximation affects the demand latency and the filter training signal. Deferring the feedback vector alone still leaves incorrect ownership and hit/miss results. |
| The LRU victim search ignores invalid-way preference. Prefetch-at-LRU skips the rank update. `cache.cc:46–55,94–105,151–166` | In a cold two-way set, a second distinct prefetch evicts the sole valid, still-pending probe at cycle 1. The other way remains invalid. The default MRU policy retains both lines. | A negative update and subsequent suppression can be caused by the replacement implementation even with space available. This applies to levels configured for LRU prefetch insertion. Default sample results used MRU. |
| A prefetch hit always promotes to MRU. `cache.cc:112–127` | With two ways, an ordinary fill X and stride fill Y compete. A redundant probe for X leaves the owner unchanged, but changes the next victim to Y. X then trains its original PC positively. Without that probe X is evicted and trains negatively. | Redundant probes can change later feedback, cache interference and net traffic without adding a lower-level request. Count tag hits separately from changes to replacement priority. |
| The L1D retains the first allocation's representative PC and probe flag. `stride_prefetcher.h:115–118,296`, `cache.cc:108–125,151–164`, `uarchsim.cc:429–435,654–660` | Stride then probe to a pending line yields no B-Fetch feedback on first demand. Probe then stride then ordinary B-Fetch gives exactly one useful event for the original probe. A second demand produces no event. | The one-owner rule is consistent within the simulator's access order. PC zero shares the unknown-owner encoding. A valid zero-PC probe can contribute an outcome count, but cannot alter the filter (`bfetch.h:244–258`). |
| Each L1D subline keeps separate feedback. Lower levels receive the probe flag on a miss without a producer PC. `cache.cc:139–148,159–165` | A 64-byte probe hitting the pending 128-byte LLC line fetched by an adjacent ordinary 64-byte request earns useful L1 feedback with a single total DRAM transfer. | A useful probe need not initiate a DRAM transfer. Probe-owned direct traffic and whole-system traffic deltas have different denominators. |
| The memory model buckets starts by integer division. `cache.h:30–61` | At `-W 20`, `reserve(19)` and `reserve(20)` return 19 and 20. | There is a one-reservation-per-bucket throughput bound. Exact minimum inter-start separation, DRAM commands, banks, row buffers, writebacks and physical bus occupancy are outside the model. |

## Positive feedback and measurement interval

`cache.cc:117–123` defines a useful L1D prefetch as the first demand tag match even if data arrives later. `uarchsim.cc:602–628` looks up the cache before resolving the store queue. A load wholly forwarded from the SQ can consume the positive event without waiting for any cache data. The default write-allocate store path also calls L1D with the demand signature (`uarchsim.cc:685–696`). The text printed at `uarchsim.cc:940–944` describes a store search at commit, whereas this call uses the modeled store execution timestamp while processing the instruction. Store-generated feedback follows the drain hook and can remain pending until the next step. There is no request-to-dependent-load linkage in a useful count. A later ordinary gate pass is recorded before queue and duplicate checks (`bfetch.h:582–598`).

Reported B-Fetch, cache, demand and full-run cycle measurements span the whole input (`uarchsim.cc:960–989`). Selecting a final branch-report epoch does not select the same ROI for B-Fetch. Publish the exact interval, queue residue, unconsumed line residue and any pending delivered-at-end callbacks. For a warmed ROI, define how a pre-ROI issue that resolves inside the ROI is assigned, and preserve state while taking separate counter snapshots.

### Directed proof of what “useful” measures

A separate executable test holds the static target load, 4 KiB stride, branch and predictor settings fixed. It changes the placement of write-allocating stores in an otherwise regular 10,081-instruction loop. With the normal threshold 3, initial counter 0 and N=64, each loop records one useful probe, one recovery and one later ordinary gate pass. The cache consumer differs.

| Loop variant | First consumer of the admitted probe | Evidence |
|---|---|---|
| Load control | The target load needs cache bytes. | Issued at 13,849, load access at 13,877, data ready at 14,011. |
| Store before target load | The store's write-allocate lookup takes the use credit. | Issued at 3,644, store access at 3,671, data ready at 3,806. |
| Previous store pending in SQ | A store and a conflicting store remove the target line from L1 before the next prefetch. The first load touching the new probe line obtains every byte from SQ. | Issued at 3,801, load access at 3,829, data ready at 3,966. |

With threshold 22 (above the maximum score of 21), every opportunity remains blocked. At N=1/window 16 each variant counts 178 useful probes. They resolve respectively as 178 cache-data loads, 178 store allocations or 178 fully forwarded loads. A window of 128 retains the same distinctions. These are constructed counterexamples to interpreting usefulness or later recovery as saved load cycles. They provide no estimate of workload prevalence. The trace generator, assertions, controls and full streams are in `test_use_sources.py` and `use-sources.jsonl.gz`.

**EOF diagnostic.** Ending the N=64 store loop on the store that first consumes the probe (3,661 instructions) gives L1D one useful prefetch, with one issued probe, no L1 redundant hit, zero delivered probe uses and zero producer recoveries. Appending exactly the following load delivers the saved positive and the recovery becomes one. In both runs the raw `U W P` record proves the cache already resolved the store's use. The residual `issued − L1 redundant − useful − unused evictions` includes cache-resolved outcomes still in transit to the filter. Consequently subtracting reported counters cannot identify resident untouched lines at EOF. The text on conservation in `docs/retry/metrics.md:24` needs this qualification. Report resolved-at-cache and delivered-to-filter separately or drain outstanding feedback with an explicit end-of-measurement policy.

## Reproduction

From the repository root, execute the following with Bash, Git, GNU Make, GCC and zlib development headers available. The second build changes only the isolated observer tree. The collector saves ordered raw stderr events and full stdout for each case. It requires byte-identical stdout from a clean run with identical arguments.

```bash
set -euo pipefail
d=$(mktemp -d)
mkdir "$d/clean" "$d/observer"
for tree in clean observer; do
    git archive 2e66acc cbp2025 | tar -x -C "$d/$tree"
done
patch -s -d "$d/observer" -p1 < audit/cache/observe.patch
make -C "$d/clean/cbp2025" -j2 cbp
make -C "$d/observer/cbp2025" -j2 cbp
g++ -std=c++17 -O2 -g -Icbp2025/lib audit/cache/cache_cases.cc \
    cbp2025/lib/cache.cc cbp2025/lib/parameters.cc -o "$d/cases"
"$d/cases" | diff - audit/cache/cache_cases.out
python3 audit/cache/observe.py "$d/observer/cbp2025/cbp" "$d/clean/cbp2025/cbp" "$d/runs"
python3 audit/cache/test_use_sources.py "$d/observer/cbp2025/cbp" "$d/clean/cbp2025/cbp" "$d/uses.jsonl.gz"
```

For the component diagnostic, rebuild the same C++ harness with `-Og -g -fsanitize=address,undefined -fno-omit-frame-pointer` in place of `-O2 -g`. Run once with `ASAN_OPTIONS=detect_leaks=1` and once with `ASAN_OPTIONS=detect_leaks=0`. The empty destructor at `cache.cc:65–66` fails to release the pointer array and blocks allocated at lines 46–48. The host leak affects repeated in-process construction. Production jobs using one simulator per process release that memory when the process exits. See `cache_sanitizer.out`.

## Interpretation and corrections

Give each issued access a simulated request time and define when tag arbitration, merge, fill, first use, eviction and filter update occur. An event queue with a stable tie rule should process those transitions in order. The model needs explicit pending-line ownership or a documented pending-line replacement policy. Test a demand arriving before issue, a demand merging after issue but before data, source contention, two L1 sublines sharing one lower-level transaction, dirty/write-allocate behavior and cross-ROI outstanding work. Separate demand-load use, store allocation, cache-data consumption, SQ forwarding, timeliness, unused eviction and unresolved outcomes in raw counters. Check event conservation with an explicit source-valid bit for architectural PC zero. Prefer invalid victims before applying the LRU insertion policy and rerun paired tests for the policies used in each proposed pilot. Timing and replacement changes both require fresh reference and revised runs.

## Fresh bundled INT observations

The observer writes ordered events to stderr. Each observed run must match a separate unmodified source build byte-for-byte on stdout. All six cases use the same bundled INT trace, 997,301 instructions, perfect core branch prediction, 4,096 BrTC entries, 2,048 MHT entries and lookahead width four. Paired output digests, operation counts and examples are in `observations/observations.json`. The compressed event streams and complete simulator reports in the same directory permit independent reclassification. The lower bound on origin time is the access start supplied to L1, before its tag latency. A callback received at a fetch cycle earlier than that start has travelled backward even under a zero-cycle tag assumption. A future-dated callback does not by itself prove a candidate decision changed.

| Bundled INT configuration | Tag hits before original request | Probe hits before original request | Callbacks consumed before causal access / delivered | Probe callbacks consumed early | Unused probes with another way invalid |
|---|---:|---:|---:|---:|---:|
| core-N0-stride0-lru0-W0 | 74 | 0 | 1039 / 1631 | 0 | 0 |
| core-N64-stride0-lru0-W0 | 74 | 0 | 1047 / 1785 | 52 | 0 |
| oracle-N64-stride0-lru0-W0 | 46 | 0 | 1445 / 3744 | 155 | 0 |
| core-N64-stride1-lru0-W0 | 108 | 0 | 900 / 1716 | 47 | 0 |
| core-N64-stride0-lru1-W0 | 63 | 1 | 824 / 1485 | 256 | 353 |
| core-N64-stride0-lru0-W20 | 68 | 0 | 1030 / 1768 | 54 | 0 |

No probe in these six bundled cases earned positive feedback from a write allocation or a fully store-forwarded load. These reachable biases appeared in the directed tests above. In the L1 LRU case, 353 of 476 unused probe evictions and 615 ordinary prefetch evictions occurred with an invalid way still available. The other sampled configurations used MRU and recorded zero such negative events.

In the stride-enabled run, 18 probes hit a tag initially requested by a zero-PC unmarked prefetch, and 26 zero-PC unmarked prefetches hit tags initially requested by probes. The source label `S` captures the stride encoding, which shares its sentinel with an unmarked B-Fetch producer at PC zero. `D` counts a redundant prefetch, with its incoming and first-request source. An allocation's source can still be identified by the observer after the first demand consumes the positive event. These reuse counts need not involve an untouched prefetch. `U` and `N` record actual first-use and unused-eviction events respectively. `L` records whether the load needed any cache bytes on its first use. `F` records delivery to the filter. `H` and `E` show strict access-time inversions relative to the tag's original request. The letters `L`, `W`, `B`, `P` and `S` in event fields stand for load, write allocation, ordinary nonzero-PC B-Fetch, marked probe and unmarked zero-PC prefetch respectively. This added provenance is observer-only.

## Invalid-way preference sensitivity

`invalid-first.patch` is an isolated diagnostic for the case above. It selects an unused way before replacing a valid line and maintains the LRU permutation when filling a formerly invalid way at LRU. All other cache timing and ownership rules are inherited. On the bundled integer sample, TAGE-SC-L core lookahead, stride disabled, the clean and modified reports were byte-identical at default MRU and N=64 (315,316 cycles). With L1 prefetch-at-LRU, prioritizing invalid ways changed the sign of the paired retry cycle delta. This experiment isolates one source of sensitivity. Both models retain host-order cache lookup and feedback.

| L1 prefetch-at-LRU | N=0 cycles | N=64 cycles | Change in cycles | N=64 probe issues | Useful / unused | Recovered PCs |
|---|---:|---:|---:|---:|---:|---:|
| Evidence checkpoint | 317,121 | 317,127 | +6 | 1,795 | 1 / 476 | 1 |
| Invalid ways first | 317,046 | 316,747 | −299 | 1,135 | 3 / 250 | 2 |

Both variants passed their expected two-way cold-set assertions. Each sample invocation processed 997,301 instructions. The `replacement/` directory contains all six full reports, matched command arguments, source patch and binary hashes. To reproduce in the same shell, run the following commands.

```bash
mkdir "$d/invalid-first"
git archive 2e66acc cbp2025 | tar -x -C "$d/invalid-first"
patch -s -d "$d/invalid-first" -p1 < audit/cache/invalid-first.patch
make -C "$d/invalid-first/cbp2025" -j2 cbp
g++ -std=c++17 -O2 -g -DAUDIT_INVALID_FIRST -I"$d/invalid-first/cbp2025/lib" \
    audit/cache/cache_cases.cc "$d/invalid-first/cbp2025/lib/cache.cc" \
    "$d/invalid-first/cbp2025/lib/parameters.cc" -o "$d/invalid-first-cases"
"$d/invalid-first-cases" | diff - audit/cache/invalid-first-cases.out
python3 audit/cache/compare_replacement.py "$d/clean/cbp2025/cbp" \
    "$d/invalid-first/cbp2025/cbp" "$d/replacement"
```
