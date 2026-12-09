# Execution-lane scheduling

**SCHED-GROW and SCHED-MASK, high severity.** The same modeled execution cycle can receive more grants than the configured number of lanes. An empty cycle can also be reported full. Both failure modes exist in pristine CBP and affect ordinary upstream demand instructions on both bundled samples. On each sample, repairing only the ring changed one mispredicted branch's simulated penalty by two cycles. In the integrated simulator, the same defect also changes measured prefetch traffic. All numerical results below are directly verified unless labeled otherwise.

## Source and historical attribution

| Revision | Observation |
|---|---|
| CVP1 root `d4cab874081139cf49a1862f59bd7610658bda55`, 25 December 2019, tagged cvp1v6 | Earliest independently built defective source in this investigation. Legacy unbounded-distance API suffices for both failures. No Git parent. Earlier competition kit descriptions do not establish earlier byte identity. |
| CVP2 `eaa83ef341f1f0de1954bbd68761cd9877513b9b`, parent CVP1 root | Adds bounded exact-cycle reservations and a query. Scheduling arithmetic survives the interface change. |
| CBP `7c98b2db91c5085d581a7ad5f6f640591c3491d8` | First implementation in this Git graph. Its parent `7e05549d5e7cc153301414660f1a3d547ba484f5` contains a README only. The two scheduler blobs are identical to CVP2. This establishes a source lineage across independent Git graphs. |
| CBP `607496629452740887dc1b90a46834cc90dda1e0` | Both the requested revision and remote main at inspection. Later edits within CBP removed unused locals, changed whitespace and matched `new[]` with `delete[]`. The index and copy statements survived. Prior mismatched deallocation in CVP1/CVP2/early CBP makes those executions insufficient on their own. They agree with the later memory-deallocation-corrected version and with exact index arithmetic. |
| Project `9dd961f`, `1700180`, `131fb62`, `2e66acc`, `0449ce4` | Same scheduler .cc/.h blobs as CBP main. Unrestricted API witness rebuilt at all five SHAs. Integration introduces more callers and changes base retention. Initial import and baseline share simulator subtree `cbaa41c72fb072b4df411012277a81e27e3e71eb`. Retry checkpoint, supplementary checkpoint and audit share `41391822f5597dfa3b9b011041286e6a79637382`. Distinct project simulator subtrees each have a whole-simulator build below. |

The public May 2018 CVPv5 mirror supplies an earlier binary. Its pinned archive (Git blob `6e0b79d64c2b395d60da08562996be1bad5e3456`) contains four members. An independent `nm -C` lookup found zero scheduler-class or lane-width symbols. A direct attempt to link the CVP1 public-ABI witness failed on the constructor, destructor, reserve and base-advance methods. This does not exclude internal scheduling code, and the archive supplies no comparison of these two failures. To reproduce, clone `https://github.com/rileytuttle/valuePrediction.git` into a fresh directory and run `bash forensic/scheduler/probe_v5.sh /path/to/valuePrediction`. [Pinned binary distribution](https://github.com/rileytuttle/valuePrediction/tree/88ca12c6df04ce46935f4718384b6ba59135aa8a/cvp1_sim_v5_noboost) · [Artifact hash, members and link diagnostics](evidence/cvp-v5.txt)

The CBP main .cc blob is `e8f854db9fd9c86c433ccb806347d1af2ab9f360` and its .h blob is `a41f250660281fd2291441a3f9e4a4a61ef0b2f3`. Each extracted path, Git blob, content SHA-256, revision and witness executable hash is recorded per row. The scheduler files carry the 2019 NCSU copyright and three redistribution conditions. No predecessor with a working equivalent dynamic ring was located. The original introducing author or pre-CVP1 commit is unestablished. The 2025 public fix for deallocation is a separate reported issue. No confirmed public report of the two indexing failures was identified in the investigation's search scope. [CVP1 source](https://github.com/eric-rotenberg/CVP/blob/d4cab874081139cf49a1862f59bd7610658bda55/lib/resource_schedule.cc#L41-L86) · [CVP2 source](https://github.com/eric-rotenberg/CVP/blob/eaa83ef341f1f0de1954bbd68761cd9877513b9b/lib/resource_schedule.cc#L41-L91) · [CBP first source](https://github.com/ramisheikh/cbp2025/blob/7c98b2db91c5085d581a7ad5f6f640591c3491d8/lib/resource_schedule.cc#L41-L91) · [Observed refs](evidence/upstream-main.txt) · [Exact historical diff](evidence/upstream-history.diff) · [File history and parents](evidence/scheduler-history.txt) · [Executable identities and observations](evidence/components.jsonl)

![Historical source movement](figures/reservations.svg)

## Two independent violations

For each resource, the grant counter for absolute cycle t must equal the number of still-live grants to t since the last base advance, bounded by width. A scan chooses the earliest eligible cycle within its bound. Queries do not reserve a lane. Advancing to b discards cycles strictly less than b. Width counts simultaneous starts for the one pool, not concurrent instructions executing over their entire latency. [Schedule, query and retirement of slots](https://github.com/ramisheikh/cbp2025/blob/607496629452740887dc1b90a46834cc90dda1e0/lib/resource_schedule.cc#L65-L121) · [Contract in original simulator](https://github.com/ramisheikh/cbp2025/blob/607496629452740887dc1b90a46834cc90dda1e0/lib/uarchsim.cc#L575-L610)

**SCHED-GROW.** At base 190, eight grants to cycle 333 occupy physical slot 77 of depth 256. The next exact-cycle request fails and the query returns 334. Request 480 extends the live span to 291. Resize chooses depth 512 and copies the count of eight into slot 77. The same cycle now selects slot 333, initialized to zero. A query returns 333. Eight more exact-cycle grants follow. No clock advanced. With width one, two increasing requests at 333 and 589 demonstrate false contention from the copied count in physical slot 77. Modulo alone has the same result at power-of-two depths. Correct relocation moves each old absolute cycle to its slot under the new index. It preserves live counts here. No expiry occurs between requests. [Resize, copy and increment](https://github.com/ramisheikh/cbp2025/blob/607496629452740887dc1b90a46834cc90dda1e0/lib/resource_schedule.cc#L41-L83) · [Diagnostic relocation diff](relocate.patch) · [Four experimental arms](evidence/components.jsonl)

![Host sequence and modeled cycle identity](figures/growth.svg)

**SCHED-MASK.** At base 200 a query at 900 grows an empty calendar to 768. Mask 767 is 0x2ff, with bit 8 clear. Absolute cycles 520 (0x208) and 776 (0x308) both select slot 520. At width one a grant to the former prohibits a grant to the latter. In a separate empty-calendar trial, reserving 776 then advancing the base to 521 clears the still-live reservation while clearing earlier aliased cycles. Another trial first reserves 512, advances to 513, then requests 520 and 776 in increasing order. The second request again fails. With modulo, 520 selects 520 and 776 selects 8, distinguishable even at depth 768. Reindexing a non-injective mask alone cannot supply distinct slots. [Index macro](https://github.com/ramisheikh/cbp2025/blob/607496629452740887dc1b90a46834cc90dda1e0/lib/resource_schedule.h#L25-L28) · [Clearing slots](https://github.com/ramisheikh/cbp2025/blob/607496629452740887dc1b90a46834cc90dda1e0/lib/resource_schedule.cc#L116-L121) · [Diagnostic index diff](index.patch) · [Witness](witness.cc)

![Independent empty-calendar alias case](figures/alias.svg)

| Diagnostic build | Grants at 333 | Reserve distinct 776 | Query live 776 after expiry | Reserve distinct 589 after copy |
|---|---:|---|---:|---|
| Original | 16 | Denied | 776 | Denied |
| Modulo only | 16 | Granted | 777 | Denied |
| Relocation only | 8 | Denied | 776 | Granted |
| Both | 8 | Granted | 777 | Granted |

Every test uses positive integer widths, nondecreasing bases, start at or above base, finite deltas zero or the supplied default, and ordinary cycle values far below overflow. The production query comment assumes all previous events to schedule have been scheduled. Both failures also reproduce in the original CVP1 public interface, which has only reserve and advance. Both can falsely refuse a distinct cycle even when reserve timestamps strictly increase. A negative control does 2,048 boundary checks over four wraps at depth 256 without growing. That control passed every tested two-argument revision and diagnostic variant. The implicit safe cases are analytically identifiable, e.g. constant power-of-two depth and unique slots over the live span. No source-implied global assumption limits a live span to 256 cycles. [One-argument witness](legacy_witness.cc) · [All returns](evidence/components.jsonl)

## From arithmetic to the upstream microarchitecture

The upstream defaults include a 1,024-entry instruction window, fetch width 16, 16 ALU and eight LDST start lanes, L1/L2/L3 latencies 3/12/50, memory latency 150, true stride enable and true I-cache modeling. The 1,024 limit counts window entries. A ready cycle can be hundreds of cycles ahead of fetch after dependent cache misses. Different instruction streams may reserve cycles out of order. Both resource bases advance to the minimum of fetch and the oldest stride request. These call paths permit wrap, outstanding reservations during growth, non-monotone start requests and depths above 512 even with default settings. In B-Fetch the oldest B-Fetch request additionally holds the base, and an exact-cycle admission competes with ordinary loads and stride. These two source changes can also affect the ALU calendar indirectly. [Parameters](https://github.com/ramisheikh/cbp2025/blob/607496629452740887dc1b90a46834cc90dda1e0/lib/parameters.cc#L30-L70) · [Allocate lane pools](https://github.com/ramisheikh/cbp2025/blob/607496629452740887dc1b90a46834cc90dda1e0/lib/uarchsim.cc#L58-L61) · [Readiness, reserve and cache](https://github.com/ramisheikh/cbp2025/blob/607496629452740887dc1b90a46834cc90dda1e0/lib/uarchsim.cc#L471-L533) · [Base advance](https://github.com/ramisheikh/cbp2025/blob/607496629452740887dc1b90a46834cc90dda1e0/lib/uarchsim.cc#L801-L806) · [Integration issue](https://github.com/Aidan-Liaw/ece752-bfetch/blob/0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb/cbp2025/lib/uarchsim.cc#L414-L450) · [Integration base](https://github.com/Aidan-Liaw/ece752-bfetch/blob/0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb/cbp2025/lib/uarchsim.cc#L863-L870)

![Simulator control and state; dashed edge is diagnostic observation](figures/control.svg)

We built the untouched upstream simulator, the same source with a read-only ledger, the isolated two-hunk diagnostic correction, and that correction plus the same ledger. For each candidate cycle actually considered, the observer compares the ring's count with an independent map of grants the simulator really made at that absolute cycle. An “offer” is one iteration of the scan. A “capacity disagreement” means one count is below width and the other is at or above it. An “overbooked grant” requires a real committed grant. The ledger accepts erroneous grants into its own history, so each comparison answers a question about the actual trajectory. The corrected build executes its own trajectory and agrees with its ledger at every offer. Clean and observed stdout matched byte-for-byte within each arm. Two further callback/slice observers verify the same reported output independently. [Observer](observer.h) · [Injection sites](instrument.py) · [Builds, commands, trace and executable hashes](evidence/upstream/manifest.json)

| Bundled sample, default predictor/CLI | Lane pool | Offers | Unequal counts | Capacity disagreements | Above-width grants | Largest depth |
|---|---|---:|---:|---:|---:|---:|
| INT | LDST | 642,492 | 1,847 | 470 | 34 | 2,816 |
| INT | ALU | 601,817 | 2,091 | 0 | 0 | 2,816 |
| FP | LDST | 744,344 | 59 | 13 | 1 | 512 |
| FP | ALU | 731,788 | 0 | 0 | 0 | 512 |

FP manifests the relocation failure without any non-power-of-two depth. INT exercises both mechanisms in the same run. The final corrected-vs-original delta on INT cannot isolate their separate magnitudes. The two mutation arms in the component table isolate them. [INT ledger](evidence/upstream/observed.int.stderr.gz) · [FP ledger](evidence/upstream/observed.fp.stderr.gz) · [Corrected INT](evidence/upstream/corrected-observed.int.stderr.gz) · [Corrected FP](evidence/upstream/corrected-observed.fp.stderr.gz)

**Two genuine upstream loads.** On INT, at fetch 55,689, uops 5,614 and 5,615 are cracked loads at PC 0x3bea34. Both start scanning at 55,699. At the next candidate, 55,700, the ring at depth 2,816 sees counts 6 and 7 respectively in slot 2,196. There are already eight, then nine, real grants. The two loads issue at 55,700, perform address generation at 55,701, and complete at 55,702. Under the corrected scheduler they issue at 55,701 and complete at 55,703. Both arms retire these uops at 58,351, constrained by older work. A changed issue time need not move retirement. On FP, load 1,351, PC 0x449d58, fetch 5,857, reaches its ready time 6,177. The physical slot at depth 512 falsely reports eight grants when six actually exist. It also rejects 6,178. Original issue/AGEN/completion are 6,179/6,180/6,183. Corrected values are 6,177/6,178/6,181. Its modeled retirement changes from 6,183 to 6,182. [Raw uop and misprediction records](evidence/callback) · [Logging points and field order](follow.py)

![Host processing of two loads at the same fetch cycle](figures/bundled.svg)

| Complete trace | Instructions | Cycles original → corrected | Conditional misses | MPKI, both | Wrong-path cycles original → corrected | CycWPPKI original → corrected |
|---|---:|---:|---:|---:|---:|---:|
| INT | 997,301 | 338,411 → 338,409 | 264 | 0.2647 | 34,305 → 34,303 | 34.3978 → 34.3958 |
| FP | 997,741 | 192,691 → 192,689 | 1,145 | 1.1476 | 61,405 → 61,403 | 61.5440 → 61.5420 |

All mispredicted conditional sequence IDs are identical across each pair. Only INT branch 8,761 at PC 0x40fa60 changes penalty, 1,532 → 1,530 cycles (fetch 68,186, restart 69,718 → 69,716). Only FP branch 2,406 at PC 0x449d9c changes penalty, 198 → 196 (fetch 6,203, restart 6,401 → 6,399). The driver advances fetch on a misprediction to the maximum of its current value and branch completion, then adds the increment above prediction cycle to wrong-path cycles. The reports' 50-percent rows equal whole-trace rows on these sub-million-instruction traces under the default million-instruction epochs. The official training script consumes those rows. This demonstrates an effect on a scoring input for two samples. Neither an official held-out aggregate nor a ranking change has been established. The upstream README's illustrative INT/FP cycle totals (338,310/193,123) differ even from the pristine local build; sample-table build identities are not pinned there. That gap cannot be attributed to this defect alone. [Branch update](https://github.com/ramisheikh/cbp2025/blob/607496629452740887dc1b90a46834cc90dda1e0/lib/uarchsim.cc#L766-L779) · [Metric aggregation](https://github.com/ramisheikh/cbp2025/blob/607496629452740887dc1b90a46834cc90dda1e0/scripts/trace_exec_training_list.py#L244-L261) · [Published illustrative rows](https://github.com/ramisheikh/cbp2025/blob/607496629452740887dc1b90a46834cc90dda1e0/README.md#L205-L214) · [Branch-level differences](evidence/callback/follow.jsonl)

### Measured path from a false lane conflict to a scoring input

The additional observers record actual output for every contributing source, including read register, last producer, timestamp, candidate, grant, completion and each forwarded byte's store writer. The branch slice is analytically derived from these directly verified records. Follow changed source-ready edges that determine the maximum eligibility in either run, preserving ties. When every byte is forwarded and the store timestamp strictly dominates the load's local search in both runs, follow the store’s timestamp. This avoids attributing an SQ-limited completion to a changed but nonlimiting load issue. This reconstructs dependencies of these observed trajectories and does not establish universal timing equivalence. [Register and issue records](evidence/slice) · [Per-offer and byte-forwarding records](evidence/origins) · [Full paths with all intermediate values](evidence/causal-paths.jsonl) · [Path derivation](causal_paths.py)

* **INT** — load 8,324 at PC 0x3bce64 reads RF[21] ready at 69,424 in both arms. The original depth-2,816 ring sees 8 and 8 at 69,424 and 69,425 despite zero actual prior grants to either cycle. It grants 69,426. The corrected trajectory has two live grants at 69,424 and grants immediately. RF[22] becomes ready at 69,492/69,490. The 14 traced uops, in producer order, are 8324, 8369, 8397, 8403, 8421, 8551, 8569, 8670, 8716, 8721, 8747, 8758, 8760 and 8761. Load 8747 completes at 69,715/69,713, then the last ALU producer sets RF[64] at 69,717/69,715. Branch 8761 consumes it, producing the two-cycle difference in restart. The ninth/tenth grants at 55,700 independently establish a width violation. The wrong-path loss on this sample traces to a later false denial.
* **FP** — the 105-uop slice with tied source maxima traces back to load 1,351. Its original and corrected outputs arrive at 6,183/6,181. The chain crosses register writes and store-to-load forwarding. For example store 2,326 sets the SQ byte timestamps at 0xffffffff2a00 through 0xffffffff2a07 to 6,363/6,361. Load 2,363 issues at 6,195 in both runs, obtains the same cache response at 6,199 and forwards all eight bytes. Its result becomes ready at 6,363/6,361. Load 2,372 uses that RF[0] value, completing at 6,367/6,365. The final producer, uop 2,405, writes RF[64] at 6,400/6,398. Branch 2,406 consumes it, resolving at 6,401/6,399. The ordinary upstream driver records that two-cycle difference in CycWP. [SQ read](https://github.com/ramisheikh/cbp2025/blob/607496629452740887dc1b90a46834cc90dda1e0/lib/uarchsim.cc#L534-L555) · [RF and SQ write](https://github.com/ramisheikh/cbp2025/blob/607496629452740887dc1b90a46834cc90dda1e0/lib/uarchsim.cc#L622-L647)

![FP service and metric chain, original/corrected values](figures/penalty.svg)

## Configuration reporting

**SCHED-ZERO, low severity.** In assertion-enabled upstream 6074966, passing either `-M 0` or `-A 0` aborts in the constructor before the first trace instruction. The parser accepts zero, the allocation branch has a null-lane mode, all arbitration sites test the pointer, and the unreachable configuration report prints “(unbounded)”. Removing just the two positive-width assertions on an isolated build allows both runs to complete the INT trace. At zero LDST it reports 337,768 cycles, and at zero ALU 338,411. The default run in that diagnostic build matches pristine stdout. CVP1 and CVP2 have the null-lane/report path without the contradictory assertions. The first CBP infrastructure commit adds the assertions to this version of the driver. CBP's source graph has no earlier driver, so the exact pre-import date of that change is unresolved. A valid alternate policy is to keep positive widths mandatory and make the CLI and report consistent. Official defaults never request zero. This is a configuration/reporting discrepancy with no demonstrated official score effect. [Argument parser](https://github.com/ramisheikh/cbp2025/blob/607496629452740887dc1b90a46834cc90dda1e0/lib/cbp.cc#L82-L107) · [Constructor](https://github.com/ramisheikh/cbp2025/blob/607496629452740887dc1b90a46834cc90dda1e0/lib/uarchsim.cc#L58-L61) · [Report](https://github.com/ramisheikh/cbp2025/blob/607496629452740887dc1b90a46834cc90dda1e0/lib/uarchsim.cc#L864-L865) · [CVP2 allocation](https://github.com/eric-rotenberg/CVP/blob/eaa83ef341f1f0de1954bbd68761cd9877513b9b/lib/uarchsim.cc#L50-L55) · [Observed diagnostic outcomes](evidence/zero.jsonl) · [Counterfactual](zero_width.py)

## Changes under B-Fetch integration

In the original import and revised project, the upstream-shaped default INT run reproduced the upstream lane-ledger counts. We separately compared three full FP configurations under the same ideal main frontend, stride disabled and bandwidth setting W=20. They differ only in B-Fetch enable and period, with width 4 and the same table sizes in enabled arms. These are integration sensitivity experiments. [Full commands, identities](evidence/project/manifest.json) · [Raw stdout and ledgers](evidence/project) · [Derived comparisons](evidence/paired.csv)

| Revised FP W20 | LDST/ALU maximum depth | LDST/ALU capacity disagreements | LDST/ALU grants above width | Cycles original → corrected | B-Fetch L1 requests original → corrected |
|---|---|---|---|---|---|
| B-Fetch off | 512 / 512 | 2 / 0 | 0 / 0 | 156,952 → 156,952 | 0 → 0 |
| Oracle, period 0 | 768 / 768 | 406 / 146 | 64 / 65 | 158,381 → 158,401 | 22,479 → 22,492 |
| Oracle, period 64 | 768 / 768 | 406 / 146 | 64 / 65 | 158,381 → 158,401 | 22,980 → 22,913 |

Under this configuration enabling B-Fetch increased conflicts and brought both rings to a non-power-of-two depth. In the two B-Fetch arms, the reported direct-conditional misses changed from 1,174 to 1,173 when the scheduler was corrected. The ideal main frontend kept reported CycWP at zero in these runs. The pristine default predictor comparison above used normal branch control. The period-64 minus period-0 request delta changed from +501 to +421. The paired cycle delta stayed zero. These counts independently reproduce the audit's archived pair under a different correction, using modulo at every depth instead of enforcing power-of-two growth. A global claim of amplification across workloads, historical frozen binaries, bandwidths or participant predictors remains unestablished. Repeat experiments whose conclusions depend on changed traffic, arbitration, bandwidth or penalties. Archive identity and independent reproduction of a scalar do not validate its interpretation as a physical hardware measurement. [Earlier project sensitivity](../../audit/hardware/README.md) · [Raw per-configuration results](evidence/project)

## Reproduction

Use a Linux x86-64 C++17 toolchain with GNU make, Git, Python 3, tar and zlib development headers. The observed compiler was GCC 14.2.0 (Debian 14.2.0-19). From a checkout of this report, run the commands below. Every build output goes in a fresh disposable directory. The project builds explicitly select the source-available cbp target. Logs, case names, compiler/link invocations, SHA-256 digests and per-run arguments are retained in the evidence directories. Shell paths and compiler versions may affect executable hashes. No executable or trace needs to be redistributed here.

```bash
set -eu
repo=$(git rev-parse --show-toplevel)
suite="$repo/forensic/scheduler"
scratch=$(mktemp -d)
git clone -q https://github.com/ramisheikh/cbp2025.git "$scratch/cbp"
git clone -q https://github.com/eric-rotenberg/CVP.git "$scratch/cvp"
python3 "$suite/run_component.py" "$scratch/cbp" "$repo" "$scratch/cvp" > "$scratch/components.jsonl"
python3 "$suite/run_upstream.py" "$scratch/cbp" "$scratch/upstream"
python3 "$suite/run_project.py" "$repo" "$scratch/project"
python3 "$suite/follow.py" "$scratch/upstream" "$scratch/callback" > "$scratch/callback.jsonl"
python3 "$suite/slice.py" "$scratch/upstream" "$scratch/slice" > "$scratch/slice.jsonl"
python3 "$suite/origins.py" "$scratch/upstream" "$scratch/origins" > "$scratch/origins.jsonl"
python3 "$suite/causal_paths.py" "$scratch/slice" "$scratch/origins" > "$scratch/causal-paths.jsonl"
diff -u "$suite/evidence/causal-paths.jsonl" "$scratch/causal-paths.jsonl"
python3 "$suite/zero_width.py" "$scratch/upstream/clean" "$scratch/zero" > "$scratch/zero.jsonl"
python3 "$suite/summarize.py" "$scratch" > "$scratch/paired.csv"
diff -u "$suite/evidence/paired.csv" "$scratch/paired.csv"
```

To reproduce the Git provenance after cloning, use the following commands. The two last diffs should be empty.

```bash
git -C "$scratch/cvp" log --all --follow -- lib/resource_schedule.cc
git -C "$scratch/cbp" log --all --follow -- lib/resource_schedule.cc
git -C "$scratch/cbp" log -G 'MOD_S|old\[|depth =' -- lib/resource_schedule.cc lib/resource_schedule.h
git -C "$scratch/cbp" blame 6074966 -L 41,62 -- lib/resource_schedule.cc
git -C "$repo" log --follow -- cbp2025/lib/resource_schedule.cc
for ext in cc h; do
  git -C "$scratch/cbp" show "6074966:lib/resource_schedule.$ext" > "$scratch/CBP.$ext"
  git -C "$repo" show "9dd961f:cbp2025/lib/resource_schedule.$ext" > "$scratch/import.$ext"
  diff -u "$scratch/CBP.$ext" "$scratch/import.$ext"
done
```

Diagram sources are in [figures](figures). The flow and sequence diagrams use Mermaid 11.17.2, beautiful-mermaid 1.1.3, jsdom 26.1.0 and literal SVG paints. The chronology uses WaveDrom CLI 3.2.0. To regenerate, run `npm install --prefix "$scratch" mermaid@11.17.2 beautiful-mermaid@1.1.3 jsdom@26.1.0 wavedrom-cli@3.2.0`, then `node "$suite/figures/render.mjs" "$scratch/node_modules"` and `"$scratch/node_modules/.bin/wavedrom-cli" -i "$suite/figures/growth.json" -s "$suite/figures/growth.svg"`. The SVGs were rasterized with Inkscape for visual review. A second investigator checked the mask, growth, scan and grant annotations against the returned values and uop ledger. The figures show modeled service opportunities and host operations. The dashed observation edge is instrumentation.
