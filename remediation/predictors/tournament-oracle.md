# Tournament, target prediction and oracle walks

**Tournament is ready for component use with committed history. Oracle is ready as a labeled direction/target and optional register-value diagnostic.** Both integrated configurations still use the host-ordered simulator. The amount of useful prefetching, core cycle counts and hardware feasibility require the separate timing integration. The target used here is B-Fetch's BTB stand-in. The simulator's own conditional direction predictor remains a separate instance, including when `-B tournament` is selected.

## Reproduced defects

| Immutable start | Correction and test |
|---|---|
| During a tournament walk the local-history overlay is keyed by all 64 PC bits. The architectural LHT aliases on PC[11:2]. Two branches 4,096 bytes apart see different histories from those that the single physical LHT slot implies. | Key speculative writes by the LHT index and apply the architectural 11-bit shift. For A=0x400, B=0x1400, initial LHR=0, PHT[0]=4 and PHT[1]=3, force the local vote. A predicts T. At B the old walk uses 0 and predicts T, while the fixed walk uses 1 and predicts N. The second queued address changes from 376832 to 327936 at generation cycle 103. Architectural tables are identical before and after each walk. |
| The BTB uses only a PC equality check against a cold pair (0,0). An indirect branch at PC zero observes a false hit and gets a target of zero. | Store an explicit validity bit. Test miss on cold PC zero, then a genuine hit on (0,0). Two in-flight indirects before first retirement both count as target misses. The third sees the learned entry. |
| Immediately after the initiating walk, `on_branch_fetch(branch_record, core_correct)` trains tournament counters, LHT, GH, JRS calibration and target predictor from the trace. The next walk can see an older branch's actual direction, whether its prediction succeeded and its taken target before execution has made those facts available. | A branch saves its tournament local index, global history, component/winner votes, JRS level or predicted indirect target at lookup. No training in the fetch hook. Existing in-order branch retirement updates from the saved metadata and the retiring instruction’s result. Direction/target tables saturate or replace their **live** values. LHT and GH shift the actual direction into their **live** histories once. Two aliases outstanding at the same saved indexes train both votes in program order. |
| `configure` only resets a subset of the object, leaving predictor histories, counters, in-flight decode snapshots, targets and engine state from a prior run. | Configuration resets the B-Fetch instance to its constructed state before applying the new settings. Tests reconfigure after learning and compare a fresh construction, including the prediction-state digest, empty pending queue and lookahead count. The externally owned core predictor has its own lifecycle. |
| The trace represents taken and target separately. For a conditional taken to PC+4, `bp_t::predict` derived N from the next address. Fetch-stop asserted that a taken conditional must redirect, and the instruction printer displayed the wrong direction. A generated loop aborts at branch one with default fetch-stop. | Carry the explicit trace direction through the existing scoring/spec-update call, retain its true-branch assertion at fetch-stop and print the encoded direction. Direction prediction accuracy and training use the encoded direction, including for a sequential target. The simulator still charges its configured penalty for a direction miss. Handling any coincident target in a redirect-only penalty model belongs to shared timing. |

The B-Fetch tournament, target table and oracle walk are project additions. The project import already contains the full-PC overlay, valid-less BTB and fetch-outcome training. The taken-to-sequential ambiguity and assertion also appear in the original upstream simulator. [Project import](https://github.com/Aidan-Liaw/ece752-bfetch/blob/9dd961f14ff42f6145f684d0d5489df379c98d49/cbp2025/lib/bfetch.h#L197) · [Audited integration](https://github.com/Aidan-Liaw/ece752-bfetch/blob/0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb/cbp2025/lib/bfetch.h#L641) · [Upstream direction inference](https://github.com/ramisheikh/cbp2025/blob/607496629452740887dc1b90a46834cc90dda1e0/lib/bp.cc#L85) · [Upstream assertion](https://github.com/ramisheikh/cbp2025/blob/607496629452740887dc1b90a46834cc90dda1e0/lib/uarchsim.cc#L746)

![A two-stage tournament walk at cycles 100–103, showing different second candidate addresses](figures/tournament.svg)

The figure shows the stage and generation timestamps from the width-one component case. The host queues the candidates synchronously. The final image was rendered at 950 pixels wide and checked against the captured queue tuples. To regenerate the vector, run `dot -Tsvg remediation/predictors/figures/tournament.dot -o remediation/predictors/figures/tournament.svg`. [Figure source](figures/tournament.dot) · [Repaired implementation](https://github.com/Aidan-Liaw/ece752-bfetch/blob/44022f31e499a1207d45629e25128a49e902f032/cbp2025/lib/bfetch.h#L693) · [Retire handoff](https://github.com/Aidan-Liaw/ece752-bfetch/blob/44022f31e499a1207d45629e25128a49e902f032/cbp2025/lib/uarchsim.cc#L404)

## State, reset and ownership

| State | Cold state and update authority |
|---|---|
| 1,024 11-bit LHT entries, local/global/choice PHTs | All LHT entries zero. Local (2,048 × 3 bits) starts at 3 and votes T at 4. Global (8,192 × 2) starts at 1 and votes T at 2. Choice (8,192 × 2) starts at 2, selecting global. Only retiring conditional branches train, with saved prediction-time indexes and votes. Update choice on disagreement toward the component that was correct. |
| Global conditional history | Zero. Committed conditional branches append direction. The low 13 bits index the global PHT/choice. Confidence uses the low eight bits. |
| Confidence | 2,048 zero 4-bit resetting counters. Per-level correct/total calibrators start at zero, giving probability 1/2 with Laplace smoothing. A retire increments the saved level's calibration counts and updates the current counter at the saved hash. At total 65,536 the two calibration counts for that level are halved. In Core mode correctness is the recorded simulator direction vs actual. In Tournament mode it is the saved tournament winner vs actual. In Oracle mode it is true, and the walk ignores the estimate. |
| Target | All 4,096 direct-mapped entries invalid. Committed taken branches replace by PC index. Indirect accuracy compares the saved lookup (including miss) with the retiring target. Counters start at zero and define the same smoothed ratio; real walks multiply confidence by this ratio on indirects. |
| Per real walk | Start with committed GH. Read tables and local history. Accumulate a private GH and latest local write per 10-bit LHT index across successive predicted conditional branches. The scratch overlay is a bounded list of up to 64 writes, searched newest first; its slots above the populated count are never read. No table writes, PRNG or rollback into main state. The engine can enqueue prefetches and update its counters and busy-until cycle. |
| Per in-flight branch | Existing decode-to-commit FIFO now carries lookup metadata and ARF snapshot together. Each commit consumes one record in program order. EOF can leave unretired branches. Reported tournament correct/branches use the committed conditional population; the separate pending-conditional count exposes the remainder. No synthetic EOF training. |
| Oracle/shadow | No learned direction/target state private to the oracle. Oracle uses true direction and taken target for the current matching record; follows learned BrTC to locate the next branch, and stops on no true match. It still uses real MHT/address generation, ports, filters and queues. Shadow uses a separate core lookahead context; `shadow=1` predicts along true history and `shadow=2` can additionally see true writes from the block just traversed. The process consults the result only for the depth scores and advances the context with the oracle edge. |
| Truth checker | Real walks consume the decoded seed PC and branch class, then predicted direction, BTB and learned BrTC type/PC. On-path direction/PC/target and true load address comparisons drive measurement counters. Real walks continue beyond the available truth records. The trace writes vector belongs exclusively to register-refreshed oracle shadow. |

Hardware accounting gives 50,176 logical bits (6.125 KiB) for the LHT plus the three PHTs. A per-walk representation can use a 13-bit GH and at most 64 × (10 index + 11 history) bits, plus occupancy and lookup/select logic. Width W requires a dependency chain or equivalent multi-branch forwarding across each group, including two distinct PCs hitting the same slot. The BTB adds one validity bit per entry. Each in-flight conditional needs 13 GH bits + 11 local-index bits + 3 votes + 4 calibration-level bits (31 bits before allocation/type/identity), plus the already recorded core vote. An indirect needs predicted-target-valid and its target on a hit. FIFO storage/ordered writes, lookup bandwidth, multiporting and cycle time are implementation costs. The simulator measures none of them.

## Visibility and timing contract

The implementation deliberately chooses committed tournament history and target training. This lower-complexity design can lag branches in flight. The original project model used immediate true-path updates. Picking a speculative main-history design would require a policy for predicted bits, per-branch checkpoints and recovery; no such hardware is assumed here. Typing the existing commit callback with the recorded core direction avoids introducing a shared scheduler or a second resolve queue.

```mermaid
sequenceDiagram
    participant H as Host stepping branch
    participant Q as Decode to retire FIFO
    participant P as Tournament and BTB
    participant W as Walk context
    H->>P: Lookup with committed history
    H->>Q: Save lookup metadata and ARF snapshot
    H->>W: Begin with committed GH
    W->>P: Read votes and targets
    W->>W: Forward predicted GH and aliased local write
    H->>P: Younger branch can read committed state
    H->>Q: Retire oldest branch with actual outcome
    Q->>P: Train saved lookup and append live histories
```

The host calls the walk inside `step` at seed fetch with a **decode timestamp** of F + DQ_LATENCY. It computes the full walk synchronously from predictor state visible to that host call. It does not dispatch actual walk stages from the decode or execute event queues. For depth index d counted from 0, the modeled lookup is at D + floor(d/W), register read at that cycle +1, candidate generation at +2. Later retirements may update tables between those nominal lookup cycles in hardware. Task 3A integration must establish event visibility and same-cycle order, and decide whether the implementation snapshots the seed view or re-reads tables on each modeled stage. It must keep the metadata bound to the same dynamic branch across stalls, multi-piece instructions, and any later flush implementation. The current simulator processes the trace's architectural stream in order.

| Directed observation | Before | After |
|---|---|---|
| A decodes at 100 and B at 101, no retirement in between | After A's fetch hook GH=1, A has a BTB hit. | GH=0 through B's lookup, A still misses. Both predictions recorded the same cold-history lookup. |
| A(T) then B(T) retire, aliasing LHT | Previously their outcomes had already advanced state. | First shifts GH/LHR to 1; second to 3. Both train local PHT[0] (4→6), global PHT[0] (1→3) and choice[0] (2→0). |
| Two stages of a **single** W=1 walk that starts at 100 | At 100 A produces local write 1; B at 101 ignores it. Wrong second candidate generated at 103. | At 100 A produces local write 1; B at 101 reads it. Correct block and generation cycle checked through the queue. |

The frozen core simulator also uses true targets/outcomes in the CBP harness's architectural speculative-update path. This branch stream contains correct-path macro-instructions. These component tests cannot establish that younger live-hardware branches could see all of the simulator's architectural core history, or that the memory hierarchy processes resulting requests chronologically. The `-b` option changes core penalty handling. B-Fetch's tournament looks up the same kinds of inputs in both modes.

## Reproduce and inspect

From the repository root, choose fresh scratch paths. The component runner archives the immutable headers and builds the same harness for both revisions. It also restores the old overlay key in a scratch candidate to verify the failure detector. Twelve fresh processes exercise glibc perturbation settings 0/85/170/255 in native base/candidate and ASan+UBSan configurations. ASan has its own allocator. Memcheck was run separately against the native component. The logical digest covers every vote/history/confidence/BTB field and target accuracy, omitting padding, addresses, statistics, FIFO and walk-local state; those last items have explicit transition checks where relevant.

```bash
bash remediation/predictors/tests/tournament.sh /tmp/tournament-check
valgrind --tool=memcheck --track-origins=yes --leak-check=full --error-exitcode=97 /tmp/tournament-check/native
python3 tests/check_retry.py
python3 remediation/predictors/tests/tournament_fallthrough.py /path/to/base/cbp /path/to/repaired/cbp /tmp/taken-fallthrough
```

The alias test perturbs future directions, PCs, targets, loads and writes while preserving seed identity. It compares the complete (load PC, address, generation cycle) issue stream, including changed truth counters. Twenty walks each accept 64 stages with the predictor digest preserved. The recording shadow returns a deliberately wrong first prediction; shadow 0/1/2 still issue identical requests, mode 2 alone sees the intervening true register write, and all stop at the same true-path boundary. Two-branch delayed JRS and indirect tests distinguish training on saved prediction state from reading newly changed tables at retirement. The encoded taken-to-sequential test uses 500 conditional edges; it checks failure on the original and committed + pending coverage on the candidate with both core penalty modes.

[Original and repaired observations, full edge-trace reports, runtime diagnostics](evidence/tournament/) · [Component and negative-control runner](tests/tournament.sh) · [Synthetic harness](tests/tournament.cc) · [Encoded trace test](tests/tournament_fallthrough.py)
