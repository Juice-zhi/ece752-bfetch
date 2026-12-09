# Predictor interfaces and timing

The production design uses one architectural TAGE-SC-L instance, one B-Fetch engine, and at most one active path walk. TAGE-SC-L, tournament, and oracle refer to the **lookahead** selector. All three still perform architectural TAGE-SC-L lookups and execution-time training. Perfect conditional branch prediction suppresses the fetch penalty and controls the fetch-group stop decision. Neither operation supplies a lookahead direction. The compiled core always uses perfect indirect target prediction in the supported configuration.

## Visibility policies

| Event | Reads | Published writes |
|---|---|---|
| Fetch | Encoded instruction, PC, current architectural history and trained TAGE tables. A separate B-Fetch fetch lookup samples tournament counter indices, component votes, confidence index and level, and optional BTB prediction. | Dynamic vote, a TAGE history checkpoint keyed by sequence and piece, and a B-Fetch sample keyed by unique micro-op sequence. |
| Individual execution | Actual direction and dynamic successor of the completing instruction. | TAGE tables train once using the owner's fetch-history checkpoint against the **current** tables, consistent with CBP update-time replay. Younger execution may train before an older branch completes. The checkpoint is then released. |
| Resolved program-order prefix | Oldest consecutive completed branches, their installed votes and actual edges. | Default core history advances once per branch. For a conditional, redo the owner-PC lookup against the lineage being advanced, then update its loop entry using the installed vote and actual direction. This step has no dependency on a still-live training checkpoint. With B-Fetch training set to resolved-prefix, publish its branch tables here too. |
| Ordered retirement | Committing macro-instruction pieces and the saved decode register snapshot. | Default B-Fetch training consumes the fetch sample here. The confidence estimator, tournament PHTs, LHT, GHR and target table see the actual branch now. BrTC links and MHT address transforms always learn at retirement in both training modes. |
| Walk step | Current shared trained tables and the private history seeded when the initiating branch decoded. Target/confidence/BrTC lookup uses its own modeled cycle. | Only private predictor history advances. A discovered block latches a register/MHT lookup for the next cycle. At the following cycle the filter and queue may admit its candidate. |

In a writeback cycle the simulator first marks all completed operations, releases the resolved branch prefix, then trains conditional TAGE tables for the completing operations in sequence order. It then retires in order, delivers available feedback, advances an existing walk, and handles new branch decodes. New fetches for that cycle follow these events. A correct-path trace can fetch ahead of unresolved history. The model has no wrong-path instruction stream, speculative load replay or general predicted-target recovery.

The primary configuration selects `core_history_policy=resolved-prefix` and `bfetch_training_policy=retirement`. A resolved-prefix B-Fetch sensitivity changes only the publication of its branch tables. The optional `cbp-fetch` core advances global/path history with actual trace direction and successor immediately at fetch. Its loop predictor initially follows the installed vote and corrects at execution using 3B's ordered before-image/replay log. This captures the competition's correct-path history abstraction. Both modes use separate dynamic fetch histories for execution-time table training. The trace omits the static target of a not-taken branch. Consequently, TAGE's IMLI exit logic cannot generally recognize a not-taken backedge. The encoded direction controls scoring even for a taken target at PC+4.

`cbp-fetch` is supported with B-Fetch disabled, tournament, or oracle, with shadow disabled. Core-directed walks and shadow observers cannot begin from fetch-time trace-informed history in that mode. A tournament-only walk reads its own branch histories, while changing the core history model can still change redirects, timing and the traces of real training events. Both core history choices and B-Fetch training choices are recorded in native identities. Legacy selectors are `--core-history` and `--bfetch-training`.

## Walk ownership

```mermaid
stateDiagram-v2
    [*] --> Idle
    Idle --> Active: eligible initiating decode snapshots history
    Active --> Active: next modeled cycle reads live trained tables
    Active --> Active: same-cycle next lane forwards private history
    Active --> Idle: depth limit, confidence, missing target or BrTC link
    Active --> Idle: reset discards context
    Active --> [*]: final snapshot and predictor shutdown
```

TAGE snapshots its circular/folded histories, loop table, chooser and PRNG. The walk initializes its own scratch. A prediction and conditional push use the same PC and context. A pushed oracle edge may differ from that prediction. Core fetch/execute never restore walk state, and walk termination clears only its context. A new begin during an active context raises an error. B-Fetch counts a busy decode and continues the existing walk. Stopping a walk keeps previously latched block/candidate work. Simulator EOF preserves pending work in the final snapshot and then discards the observer. Reconfiguring a component clears its tables, queues, latches and monitors. The TAGE setup reconstructs all cold tables and outstanding checkpoints before the first prediction.

Tournament snapshots all 1,024 local histories and the global history at begin. Two PCs sharing an LHT slot share its private forwarded value, and subsequent architectural training cannot rewrite a walk's base for an untouched slot. Its counter/choice tables remain live. Software stores 1,024 16-bit words per active tournament walk, representing 1,024 11-bit histories. This is analytical storage, with no measured physical area or copying latency. The paper's branch-directed lookahead separates the speculative path from the commit-trained address transform. Charging for predictive ports, snapshot creation and arbitration in silicon remains a separate study. [Original paper and simulator inventory](../simulator/bfetch.md) · [Upstream lineage and TAGE assumptions](../predictors/tage.md)

The oracle selects direction and target from a sealed trace annotation. Mode 1 scores a private core context on that path. Mode 2 additionally delivers true intervening register writes through the observer-only input. TAGE ignores these writes. Ordinary TAGE and tournament cannot use truth to choose direction, target or address, or alter filtering and admission. Realizable projected register inputs have separate RBias and B-Fetch selectors and carry walk identity, block, depth, service cycle, register and producer provenance. Both pointers are absent in all current campaign cells. B-Fetch retains lookup-owner identity through its delayed address stage. The official RUNLTS integration and projected-register gates are documented separately. [RUNLTS boundary](runlts.md)

## Verification

The shadow experiment rebuilds an immutable simulator twice. The diagnostic executable hashes ordered architectural prediction, history publication and execution-time training records. Every 4,096 callbacks and at termination it also fingerprints the complete tables, history, outstanding checkpoints, replay and scratch using the 3B semantic serializer. A separate observer records when successive steps of one walk are separated by a later architectural callback and at least one modeled cycle. Each diagnostic stdout must match its uninstrumented control. All common report fields, the ordered stream and sampled state must match across shadow settings 0, 1 and 2. The phased synthetic has no data accesses. The full bundled runs include actual prefetch traffic.

| Input on merge e79ed11 | Architectural callbacks | Walk steps in each scoring mode | Steps separated by architectural activity |
|---|---:|---:|---:|
| Synthetic phased loop | 15,353 | 5,299 | 4,626 |
| Bundled INT | 439,625 | 197,429 | 98,443 |
| Bundled FP | 371,253 | 159,956 | 67,732 |

Every paired check passed, including a clean rebuild on the native-interface checkpoint 4ee7d20. Revision 14b7ada with ideal disjointness also preserved every paired architectural fingerprint and common report line. The INT observer took 140,579 steps, including 100,158 separated by intervening architectural work. FP had 117,980 and 81,825 respectively. The phased loop remained at 5,299 and 4,626. The static ELF SHA-256 `d27e7e68ec72aa35677ce00a9650a1245ace626c67415f4e05a7462d1e2d8a42` separately replays the nine native reports against the instrumented-source reference. The archives include source and ELF identities, compiler commands, trace hashes, native reports and complete fingerprint streams. [Predictor merge](evidence/shadow-integration.json.gz) · [Native merge](evidence/shadow-native.json.gz) · [Final primary model](evidence/shadow-ideal.json.gz) · [Exact static ELF](evidence/shadow-release.json)

The synthetic [timing fixture](tests/predictor_timing.cc) forces a loop hit, younger execution before an older prefix, an aliased tournament index and live training between walk steps. It compares ten full architectural snapshots per observer arm and explicitly checks lifecycle and dynamic owner rejection. [Fault controls](evidence/predictor-mutants.json) reintroduce seed leakage, stale lookup ownership, live LHT contamination and loss of dynamic sequence identity. Each fails the intended behavioral check after successful compilation.

```sh
p=remediation/integration
python3 "$p/tests/predictor_integration.py" e79ed11 /tmp/shadow.json.gz
python3 "$p/tests/predictor_integration.py" 14b7ada /tmp/ideal.json.gz --memory-policy ideal_disjoint
python3 "$p/tests/predictor_release.py" "$static_elf" /tmp/ideal.json.gz /tmp/static-replay.json
python3 "$p/tests/predictor_mutants.py" --record /tmp/mutants.json
python3 "$p/tests/predictor_policies.py" cbp2025/cbp --record /tmp/policies.json.gz
bash remediation/simulator/tests/check_resolved_history.sh
python3 remediation/predictors/tests/tage_verify.py --record /tmp/tage.json.gz
bash remediation/predictors/tests/tage_contract.sh
g++ -std=c++17 -O2 -Icbp2025 remediation/predictors/tests/tage_folds.cc -o /tmp/folds
/tmp/folds
```

![Measured branch callback timing](figures/predictor-timing.svg)

The four-instruction policy witness records every fetch, completion, conditional training, history advance, B-Fetch branch-table update and retirement. In the primary model, branch 3 trains at cycle 223 but its history waits for branch 2 through cycle 439. Branch 1 publishes history at 223 while B-Fetch waits until its retirement at 438. The resolved-prefix training alternative moves that B-Fetch write to 223. The CBP history abstraction moves branch 3's history to its fetch at 212. The diagram uses discrete event columns and displays same-cycle callbacks in recorded host order. The fixture also requires both prohibited core/observer combinations to fail before simulation. [Raw policy discriminator](evidence/predictor-policies.json.gz) · [Figure generator](figures/predictor_timing.py)

For the incremental-build gate, changes to the TAGE header and then `lib/bp.cc` each reached a marker in the running program through ordinary Make. Changes to `lib/cbp.cc` and `lib/trace_reader.h` changed the linked ELF. A link-flag change removed its build ID, an optimization-level change rebuilt objects in both directories, and unchanged commands preserved the timestamp. The same archive records the independent folded-history comparison and delayed owner test. [Commands, marker observations and full build logs](evidence/predictor-build.json.gz)

The 3B synchronous integrations remain pinned historical experiments. The current simulator supersedes their single host-call walk timing. Original predictor defects, pre-reset state, recovery under both younger/older resolution orders, and the independent mathematical folded-history reference remain separately reproducible. [3B test contract](../predictors/integration.md) · [Directed core verification](evidence/tage-directed.json.gz) · [3A direction-at-fallthrough counterexample](../simulator/resolved-history.md)

## Publication build

Revision `87cf77515f15b5d6e60233d688e534cb81ee90fc` produced static ELF SHA-256 `a5892f22f6acf44c59758af98170c5c03c84fe29eb99786e59656264ca74244a`. Its nine stride-disabled oracle shadow runs reproduced the complete 14b7ada reports byte for byte. The four policy witnesses reproduced every recorded event and both excluded combinations reproduced the expected rejection. The replay verifies the ELF hash and size against its build receipt and the source tree against Git. [Publication replay](evidence/shadow-publication.json) · [Policy events and rejections](evidence/predictor-policies-publication.json.gz)

```sh
p=remediation/integration
python3 "$p/tests/predictor_release.py" "$static_elf" "$p/evidence/shadow-ideal.json.gz" /tmp/publication-shadow.json --build "$build_receipt"
python3 "$p/tests/predictor_policies.py" "$static_elf" --record /tmp/publication-policy.json.gz
```
