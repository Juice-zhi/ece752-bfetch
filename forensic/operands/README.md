# Operand readiness in the CBP timing model

**OP-1 · High for dependency-sensitive timing.** Four guards in the public CBP implementation test operand A's register number while reading the readiness timestamp for B or C. A valid register 65 in A suppresses both waits. We verified the normal execution path in fresh historical binaries, including a default-configuration synthetic branch whose misprediction takes 12 cycles in stock CBP and 26 with a four-token diagnostic correction. We found zero opportunities for this defect in the two bundled workloads. Their complete stdout reports match byte for byte across the two builds.

## Evidence record

| Field | Finding and strength |
|---|---|
| Governing invariant | **Documented and analytically established.** Each valid, non-constant input imposes its own data-ready time on issue eligibility. The released framework explicitly schedules by register dependencies, execution latencies and structural constraints. [Organizer's framework](https://ericrotenberg.wordpress.ncsu.edu/cbp2025-simulator-framework/) |
| Earliest verified defective CBP revision | **Directly verified.** Public infrastructure snapshot 7c98b2d includes all four guards. Its Git parent 7e05549 contains only a README. The import establishes first appearance in that Git graph. The internal editing step and its author remain unknown. [Earliest helper](https://github.com/ramisheikh/cbp2025/blob/7c98b2db91c5085d581a7ad5f6f640591c3491d8/lib/uarchsim.cc#L160-L193) · [Earliest normal path](https://github.com/ramisheikh/cbp2025/blob/7c98b2db91c5085d581a7ad5f6f640591c3491d8/lib/uarchsim.cc#L441-L472) |
| Earlier comparator | **Directly verified by source.** Related CVP2 v2.2, 6620860, checked the timestamp for each valid operand; its 65-entry file defined registers 0–64. That format cannot accept these CBP register-65 tests. There is no verified unaffected CBP implementation on the main ancestry before the snapshot. [CVP2 helper](https://github.com/eric-rotenberg/CVP/blob/6620860424c0874b70d23f543b1fe6e13b0f1e54/lib/uarchsim.cc#L134-L158) · [CVP2 register file](https://github.com/eric-rotenberg/CVP/blob/6620860424c0874b70d23f543b1fe6e13b0f1e54/lib/uarchsim.h#L32-L38) |
| Attribution | **Inherited upstream.** The upstream 6074966 trace reader blob is identical to the project's trace reader in every listed checkpoint. The project changed other parts of uarchsim.cc. All four erroneous statements survive. Pickaxe finds the first CBP infrastructure commit and the first project import in their respective graphs. The import, baseline, retry and audit-checkpoint rebuilds give the same directed cycle counts. [Blob IDs, SHA-256s, parents and guards](raw/history.txt) · [Lineage figure](figures/lineage.svg) |
| Operational trigger | A = 65 and a valid B or C supplies a nonzero register whose RF timestamp exceeds fetch plus pipeline fill and other effective waits. Later arbitration or fetch stalls can mask a local error at the output. Ignoring an already-ready source cannot move the issue time. A valid B or C containing register 65 while A is ordinary causes an unnecessary lookup of RF[65], which is initialized to zero and protected from writes. |
| Source and repair | **Directly verified.** In lib/uarchsim.cc, own B/C IDs replace A at upstream 177, 184, 483 and 490. Project equivalents at 203, 210, 558 and 565. Two pairs, one bug. [Four single-operand edits](own-operand.patch) · [Upstream normal path](https://github.com/ramisheikh/cbp2025/blob/607496629452740887dc1b90a46834cc90dda1e0/lib/uarchsim.cc#L471-L505) · [Upstream helper](https://github.com/ramisheikh/cbp2025/blob/607496629452740887dc1b90a46834cc90dda1e0/lib/uarchsim.cc#L161-L196) · [Project normal path](https://github.com/Aidan-Liaw/ece752-bfetch/blob/0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb/cbp2025/lib/uarchsim.cc#L548-L580) |
| Depth of evidence | **Directly verified** on synthetic instructions, in a component-only helper test, and via negative bundled scans and runs. **Inferred** that a producer may suppress constant operands except store data. **Unestablished** for any non-bundled official trace, published ranking or project workload containing a consequential example. [Independent reproduction](reproduce.sh) · [Prior-report search](../upstream/lineage-and-reports.md) |
| Consequences and scope | The defect changes the RF scoreboard, ALU lane request, completion, and branch recovery in a controlled input. Project code also passes completion to B-Fetch's register-write recorder. A resulting change in historical B-Fetch address generation is unmeasured. This path predates B-Fetch. [Project RF write and B-Fetch recording](https://github.com/Aidan-Liaw/ece752-bfetch/blob/0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb/cbp2025/lib/uarchsim.cc#L665-L682) |
| Public record and licenses | Coverage of known reports is limited to the reviewed sources. The CBP uarchsim files carry NCSU's three-condition redistribution notice. The reader header contains an Unlicense dedication and identifies gzstream's LGPL origin. No upstream trace, binary or third-party simulator source is vendored here. [Pinned simulator header](https://github.com/ramisheikh/cbp2025/blob/607496629452740887dc1b90a46834cc90dda1e0/lib/uarchsim.cc#L1-L25) · [Reader notices](https://github.com/ramisheikh/cbp2025/blob/607496629452740887dc1b90a46834cc90dda1e0/lib/trace_reader.h#L1-L35) |

## Input legality and producer reachability

The compressed records contain the little-endian 8-byte PC, 1-byte class, ordered input IDs, output count, ID and integer result. No instruction opcode or source values are stored. The upstream reader recognizes register 65 as the zero register, 31 as SP, 64 as flags, and 32–63 as SIMD. It pushes the raw source IDs in file order. For scalar non-store, non-base-update pieces it assigns up to three successive inputs directly to A/B/C. A scalar input with one integer output yields one piece. No zero filter, input deduplication or scalar sort intervenes. Sorting copies for load base-update detection does not reorder the scalar ALU inputs. Stores use their own base, optional offset and data conventions. [Format and register map](https://github.com/ramisheikh/cbp2025/blob/607496629452740887dc1b90a46834cc90dda1e0/lib/trace_reader.h#L45-L67) · [Raw order](https://github.com/ramisheikh/cbp2025/blob/607496629452740887dc1b90a46834cc90dda1e0/lib/trace_reader.h#L746-L755) · [Cracking and slot selection](https://github.com/ramisheikh/cbp2025/blob/607496629452740887dc1b90a46834cc90dda1e0/lib/trace_reader.h#L495-L625)

The audit's first three tests are abstract four-cycle ALU records. A recorded class accepts no opcode field with which to authenticate the generator's opcode classification. To test real register semantics, our independent cases use A64 ADD (shifted register) and MADD. LLVM disassembled the 32-bit encodings below. X1 begins at 5. The same value flows across every write. Constant output across this particular run does not eliminate the semantic dependence: choosing another input value changes the result.

| Case | A64 word and instruction | Raw source IDs | Result |
|---|---|---|---|
| ADD control | 8b1f0021 · add x1,x1,xzr | 1,65 | Incoming X1 |
| ADD in B | 8b0103e1 · add x1,xzr,x1 | 65,1 | Incoming X1 |
| MADD in C | 9b0207e1 · madd x1,xzr,x2,x1 | 65,2,1 | 0 × X2 + incoming X1 |
| Independent control | 8b0203e1 · add x1,xzr,x2 | 65,2 | Live-in X2 = 7, no inter-instruction RAW |

These prove ISA-admissible operand orders and consumer acceptance of hand-encoded records. The mapping of MADD to the four-cycle slow-ALU class is an explicit harness choice; the ordinary ADD creates a real missing edge with the one-cycle class alone. The lack of opcodes in the corpus means disassembly of these selected words cannot establish what the official recorder emits for them. [Decoded encodings](raw/encodings.txt) · [Generator](chains.py) · [A64 ISA overview](https://developer.arm.com/-/media/Files/pdf/graphics-and-multimedia/ARMv8_InstructionSetOverview.pdf)

We scanned *every* macro record and resulting micro-op in both bundled files using unmodified upstream TraceReader. Every recorded source ID 65 was a store data input. None was a store base or index. Every post-cracking occurrence was in B of a store. The source pattern is already absent before the upstream reader processes slots. This rules out cracking as the explanation for the two negative scans. A universal ascending-register-ID sort would also keep 65 out of A. The raw ALU records falsify that general sorting rule: 37,295 of 75,308 multi-input ALUs in INT and 37,495 of 90,046 in FP contain an inversion. The first FP example has inputs 3,0. A rule specific to constants, other producer ordering and the instruction mix remain possible. Searches for a CBP2025 recorder, zero-register ordering rule and prior reports yielded public consumer code and framework documentation. Neither source supplied a producer rule that would establish a corpus-wide exclusion. The framework links a full dataset released after the workshop. Retrieval of the Zenodo record and training Drive folder from this environment returned HTTP 403; no full-corpus run was attempted. [Full scan](raw/scan.txt) · [Reader-based scanner](scan.cc) · [Official release information](https://ericrotenberg.wordpress.ncsu.edu/cbp2025-simulator-framework/)

| Bundle | Macro instructions | Decoded pieces | Raw store-data zeros | A=zero with genuine B/C |
|---|---:|---:|---:|---:|
| INT | 997,301 | 1,138,403 | 26,107 | 0 |
| FP | 997,741 | 1,313,295 | 5,294 | 0 |

## From a trace byte to an issue cycle

The host reads and schedules one piece at a time in cbp.cc. In the MADD witness, the first two macro records are at 0x1000 and 0x1004. Both have modeled fetch cycle 0 in the controlled configuration. For seq 0, the simulator starts at floor 10, gets ALU cycle 10, adds four cycles, and writes the value **14** to readiness slot RF[1]. At the next host step the readiness timestamp already exists although the modeled consumer has also fetched at 0. Seq 1 passes its C-valid check. The nested A check fails on 65, so stock keeps 10 and schedules another lane at 10. Corrected C=1 applies max(10,14), reserves a lane at 14, finishes at 18 and writes 18. There is no lane scarcity that can explain the difference. Source operands, lane width and latency are identical. [Stock events](raw/madd_C.obs.txt) · [Corrected events](raw/madd_C.fixedobs.txt) · [Latency and RF publication](https://github.com/ramisheikh/cbp2025/blob/607496629452740887dc1b90a46834cc90dda1e0/lib/uarchsim.cc#L560-L571) · [RF write](https://github.com/ramisheikh/cbp2025/blob/607496629452740887dc1b90a46834cc90dda1e0/lib/uarchsim.cc#L617-L631)

![Dependency graph from file record to modeled completion and a separate branch experiment](figures/reader.svg)

![Actual producer and consumer reservation and completion events at cycles 10–18](figures/issue.svg)

Pulses indicate start or completion **events**. RF readiness timestamps and drawn arrows are simulator state and data dependencies. These diagrams do not imply physical bypass wires or a particular hardware issue-queue circuit.

| 32-record input | Stock / diagnostic, isolated fetch | Stock / diagnostic, default architecture |
|---|---:|---:|
| Slow A / B / C (class-level audit controls) | 138 / 138 · 15 / 138 · 15 / 138 | 350 / 350 · 289 / 350 · 289 / 350 |
| ADD, true dependency in A | 42 / 42 | 301 / 301 |
| ADD, true dependency in B | 12 / 42 | 286 / 301 |
| MADD, true dependency in C | 15 / 138 | 289 / 350 |
| Independent ADD | 12 / 12 | 286 / 286 |

The isolated fetch argument is `-F 16,16,0,0,0`. Each uncontended slow-ALU result waits four cycles in the corrected chain. The stock 32-record case fits 16 starts at 10 and 16 at 11, finishing by 15. Default settings re-enable I-cache and fetch-stop constraints. The project-only `-N` argument was omitted across revisions, and the branch-free, memory-free fixture never trains a stride prefetch. Original/corrected JSONL includes every binary digest and uncompressed trace digest. The combined observer repeats each timing pair. [Upstream original](raw/upstream.jsonl) · [Four-token correction](raw/fix.jsonl) · [Upstream defaults](raw/upstream.default.jsonl) · [Corrected defaults](raw/fix.default.jsonl)

## When a missing wait changes a branch metric

A separate ISA-grounded sequence contains 31 ordinary `ADD x1,xzr,x1` records, then taken `CBNZ x1,+8`, then a consumer at the actual target. The branch at 0x107c reads X1 from slot A correctly. Its producer was allowed to finish early. With the unmodified default reference predictor and standard configuration, seq 30 finishes at 286 in stock and 300 after the guard change. The branch fetches at 275 in both arms. It starts at 286/300 and finishes at 287/301. Both builds mispredict it. The modeled recovery takes 12/26 cycles; the target fetch completes at 499/513 after I-cache service. The final instruction finishes at 510/524. The simulator's epoch-accounted CycWPPKI is 1000 times wrong-path cycles divided by 33, yielding 363.6364/787.8788. Mispredictions per thousand instructions stay at 30.3030. The short trace occupies one epoch, so the table labeled “50 Perc instructions” covers the entire trace. [Stock recovery](raw/branch31.obs.txt) · [Corrected recovery](raw/branch31.fixedobs.txt) · [Fetch redirection and wrong-path accounting](https://github.com/ramisheikh/cbp2025/blob/607496629452740887dc1b90a46834cc90dda1e0/lib/uarchsim.cc#L766-L779) · [Epoch denominator](https://github.com/ramisheikh/cbp2025/blob/607496629452740887dc1b90a46834cc90dda1e0/lib/bp.cc#L297-L319)

![Modeled resolution and recovery cycles for the 31-ADD taken-branch fixture](figures/branch.svg)

The control with untaken CBZ has zero wrong-path cycles in both builds. Moving the taken branch to the next cache line after 32 ADDs produces the same 11 wrong-path cycles in both builds. The two controls demonstrate why a missed RAW edge need not alter the reported penalty. Each pair uses the same source, input, compiler, predictor and config. The corrected simulator differs at the four guards only. The observation-only builds reproduce all branch-table fields. [Stock output rows](raw/branch.upstream.txt) · [Corrected output rows](raw/branch.fix.txt) · [Inputs and commands](branch_tail.py)

## The load helper has a narrower scope

The private oracle helper repeats the guard error before try_schedule and the one-cycle AGEN increment. With RF[1]=100, fetch=0, pipeline fill=10 and no slot contention, a direct call returns 101 when the nonzero ID is in A and 11 in B/C. The correction returns 101 for all placements. This white-box test deliberately passes abstract tuples and proves the helper's arithmetic. Normal CBP calls the helper only under value prediction in its load-hit/miss track. Defaults disable value prediction and select track 0. Normal scalar loads use a base register or SP. XZR is not a legal A64 address base for the usual base+offset loads. An XZR index behind a real base imposes no extra dependency. We found no official load whose capture order makes the suspicious helper guard consequential and claim no official-load timing result from this unit test. [Direct call](load_helper.cc) · [Stock](raw/helper-upstream.txt) · [Corrected](raw/helper-fix.txt) · [Track gate](https://github.com/ramisheikh/cbp2025/blob/607496629452740887dc1b90a46834cc90dda1e0/lib/uarchsim.cc#L124-L153) · [Default parameters](https://github.com/ramisheikh/cbp2025/blob/607496629452740887dc1b90a46834cc90dda1e0/lib/parameters.cc#L27-L41)

## Bundled architectural and scoring-field observations

With the unmodified default predictor and no CLI options other than the input, the stock and corrected binaries produce identical complete reports for both files. The INT sample has 338,411 cycles, 264 direct-conditional mispredictions and 34,305 wrong-path cycles. The FP sample has 192,691, 1,145 and 61,405 respectively. The published README examples have 338,310, 264 and 33,348 for INT, and 193,123, 1,140 and 61,660 for FP. We reproduced the trace sizes, branch counts and INT misprediction count. The zero opportunities plus identical corrected output exclude this guard as the explanation for those example discrepancies under these inputs. An independent rebuild at c4953f5 reproduced both published example rows exactly. This supplies a historical match; the exact executable used to author the README was not archived. [Historical rebuild](../upstream/README.md) [Stock INT](raw/sample_int_trace.upstream.txt) · [Corrected INT](raw/sample_int_trace.fix.txt) · [Stock FP](raw/sample_fp_trace.upstream.txt) · [Corrected FP](raw/sample_fp_trace.fix.txt) · [Published examples](https://github.com/ramisheikh/cbp2025/blob/607496629452740887dc1b90a46834cc90dda1e0/README.md#L202-L213)

The synthetic result demonstrates movement in a competition-relevant per-trace input. It supplies no estimate of incidence or movement for the scored corpus, contestants, or rankings. Attribute neither the scheduler's bundled effect nor any historical project speedup to this operand guard without checking upstream-format inputs. [Competition rules and measurement window](../upstream/README.md)

## Reproduction and figure review

From the fork checkout with the pinned historical objects, run the following. A new scratch directory is required. Build dependencies used were GCC/g++ 14.2.0, GNU make, zlib, patch, Python 3, Git and LLVM 19's shared library for the disassembly check. The first infrastructure revision ships its sample predictor under sample_branch_predictor/ though its Makefile expects it at the root; the script copies its own two files there. No simulator statement is altered for this adaptation. All later original arms build pristine source. [Exact build, instrumentation and run sequence](reproduce.sh)

```bash
bash forensic/operands/reproduce.sh /tmp/operand-forensics-new
python3 forensic/operands/check.py forensic/operands/raw
git clone https://github.com/eric-rotenberg/CVP /tmp/operand-cvp
bash forensic/operands/history.sh /tmp/operand-forensics-new/upstream /tmp/operand-cvp .
```

A second end-to-end invocation in a new directory rebuilt all nine simulator arms. Every one of the 27 comparable evidence files matched the initial run byte for byte, including all recorded ELF hashes. [Replay verification](raw/second-run.txt)

The script writes build logs, complete simulator stdout/stderr, input payloads, JSONL observations, and decoded inventories to scratch. The committed raw directory retains compact observations, both complete bundled reports per arm and decisive event traces. Each printed sequence number is zero-based. Invalid slots in observation logs are UINT64_MAX. A figure reviewer independently checked the ring-independent issue times, source slots and chronology. Visual inspection of rasterized exports led to explicit SVG paint colors and separate waveform labels. Editable sources and SVGs are in [figures](figures). To regenerate them, copy that directory to scratch and run the following there.

```bash
npm install --no-save beautiful-mermaid@1.1.3 wavedrom-cli@3.2.0
PATH="$PWD/node_modules/.bin:$PATH" node render.mjs
```
