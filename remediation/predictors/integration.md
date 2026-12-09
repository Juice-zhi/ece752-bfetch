# Integrated predictor checks

The complete inputs are the repository's two bundled samples and its generated phased loop. The loop has 14,913 instructions, 5,020 conditional branches, no memory operations and no prefetch requests. It makes it possible to isolate observing a predictor from issuing a request. The integer and floating-point samples exercise actual candidate generation, prefetch traffic and pipeline timing. These runs use entire reports from start to EOF with no warmup split or workload selection. The simulator ends at the trace boundary with potentially outstanding operations.

## What the observer changed

On the starting simulator, enabling oracle shadow scoring on the phased loop changed conditional misses from 130 to 136. Both runs took 5,022 cycles with branch misprediction penalties suppressed by `-b`. An instrumented build bracketed the synchronous `on_branch_decode` call. It found 260 calls that changed the architectural seed among 5,313 decode calls. The first occurred at sequence 566, PC 0x10f08, decode timestamp 397. Entry seed `bb9f30ad78768720` became `50f3a663520d400d` before this branch's fetch-prediction callback. These counts measure net changes across the callback. A walk can draw more than once, and a decode can skip a busy engine. [Starting predictor adapter](https://github.com/Aidan-Liaw/ece752-bfetch/blob/0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb/cbp2025/cond_branch_predictor_interface.cc#L25) · [Starting caller](https://github.com/Aidan-Liaw/ece752-bfetch/blob/0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb/cbp2025/lib/uarchsim.cc#L818)

On the candidate, both scoring settings on the same perfect-core loop produced 138 misses in 5,022 cycles. They agreed on all 15,341 ordered architectural callback events through their rolling digests, all four sampled complete-state digests, and every common report line. No decode callback changed the architectural seed. The difference between the base and candidate scoring-off results includes changes to architectural loop recovery, initialization and other predictor semantics. The observer test fixes the implementation and toggles scoring within it. [Full failing and passing reports](evidence/integration/) · [Per-case comparison](evidence/integration/comparison.txt)

The full FP sample also exposes architectural consequences under realistic conditional-branch penalties. On the starting oracle simulator, adding shadow scoring changed cycles from 196,518 to 196,656, conditional misses from 1,161 to 1,160 out of 111,265, and issued requests from 11,973 to 11,958. The instrumented simulator observed 832 decode callbacks modifying the architectural seed among 148,723, beginning at sequence 191,722 (PC 0x402564, decode stamp 45,021). Both corrected FP scoring arms had 196,332 cycles, 1,155 misses and 11,618 issues. The original INT oracle control retained identical cycles, misses and issues. All 42 original diagnostic runs matched their uninstrumented counterparts' complete stdout. [Base native runs](evidence/integration/base-native.json.gz) · [Base diagnostic streams](evidence/integration/base-diagnostic.json.gz)

## Disabled and issuing controls

| Whole bundled sample | Conditional penalty | Base → candidate conditional misses | Base → candidate cycles | First unequal sampled callback stream |
|---|---|---:|---:|---:|
| FP, B-Fetch off | Suppressed | 1,172 → 1,183 | 156,854 → 156,854 | 4,096 |
| FP, B-Fetch off | Modeled | 1,148 → 1,152 | 196,936 → 196,582 | 45,056 |
| INT, B-Fetch off | Suppressed | 267 → 268 | 349,333 → 349,333 | 4,096 |
| INT, B-Fetch off | Modeled | 262 → 262 | 368,526 → 368,526 | None through 439,621 events |

Corrections to the architecture's loop recovery and predictor reset can change fetch directions even without B-Fetch. The first three rows changed architectural callback streams while `on_branch_decode` was never invoked. The fourth retained byte-identical complete stdout and the same event stream including per-event seed, path and cursor. Complete-state digests for different layouts cannot be equated. The checks give a source-version comparison without attributing each miss to one particular edit. [Disabled controls, first differing sampled callback and report line counts](evidence/integration/comparison.txt)

With core-directed prefetching and suppressed penalties on FP, before/after issues were 21,682/21,369. Both took 156,792 cycles, while conditional misses moved from 1,167 to 1,183. The base recorded 87 seed changes directly within decode callbacks. The candidate recorded zero across all 148,723 callbacks and zero sampled complete-state changes. Changing B-Fetch training timing and predictor recovery can alter future issues, stalls and branch-resolution order. Observational equality is required within a matched configuration. Comparing actual prefetching with B-Fetch disabled exposes those separate modeled effects. [Enabled control reports and transitions](evidence/integration/candidate-diagnostic.json.gz)

## Reproduce

From the repository root, use a new scratch directory. The builder exports the immutable starting tree, overlays current predictor and simulator source for the candidate, and builds each normal ELF with the project's default GCC C++17 `-O3` recipe. The default `PERFECT_INDIRECT_PRED=true` applies in all cases. The diagnostic variant is a separate ELF. Build logs remain under the specified scratch, input source hashes, compiler version and ELF hashes are also embedded in the four archives. Python 3 and the repository build dependencies are required.

```bash
set -eu
s=$(mktemp -d)
p=remediation/predictors/tests
out="$s/results"
mkdir "$out"
for variant in base candidate; do
    python3 "$p/integration.py" build "$variant" "$s"
    for kind in native diagnostic; do
        python3 "$p/integration.py" "$kind" "$variant" "$s" "$out/$variant-$kind.json.gz"
    done
done
python3 "$p/integration_verify.py" "$out"
python3 "$p/integration_runtime.py" "$s/candidate" "$s/heap" "$out/heap.json.gz"
python3 "$p/integration_rebuild.py" run "$s/candidate" "$out/final-rebuild.json.gz"
python3 "$p/integration_rebuild.py" verify "$out"
```

The collector starts a fresh process for every execution. Per build, the 42 cases include B-Fetch off, tournament, core and oracle with shadow settings 0, 1 and 2 on each complete input. Each runs with perfect (`-b`) and ordinary modeled branch penalties, with stride disabled (`-N`), and maximum walk depth 32. The generated loop also runs at maximum depths 1 and 8 with all three oracle observer settings. Every enabled case uses `brtc=4096,mht=2048,width=4,probe=64`. The core TAGE predictor still predicts and trains in both penalty configurations. RUNLTS has separate evidence. Limiting the traces and parameter combinations to a fixed test suite keeps these checks independent of any performance campaign.

The candidate measured in the 42-case matrix contains the corrected predictor and retirement handoff. The final production checkpoint also changes a trace-record debug printer to show the encoded direction, corrects a C++ type-name collision with the CLI-disabled indirect predictor, clarifies `CoreLookahead` comments and updates Makefile dependencies and link order. A subsequent clean build of that checkpoint covers seven cases on both ELF variants, including full FP with core-directed requests, full INT with ordinary penalties and oracle shadow off/on, two full B-Fetch-disabled controls and the phased loop with shadow off/on. The rebuild verifier compares every byte of stdout and diagnostic stderr to the 42-case matrix for those cases and checks the changed source paths. [Final production checkpoint](https://github.com/Aidan-Liaw/ece752-bfetch/tree/477b6634eec531d5b67a62e2cc03e4f53daeb7cb/cbp2025) [Final rebuild](evidence/integration/final-rebuild.json.gz) · [Build logs](evidence/integration/builds.json.gz)

## Scope of the state comparison

The diagnostic code is inserted into disposable sources. At each architectural prediction, history advance and conditional resolution, its ordered stream includes the event kind, sequence, piece, PC, operation-specific inputs, seed, path history, ring cursor and number of live prediction checkpoints. The prediction event includes direction and prediction cycle. History advance includes branch type, predicted and resolved directions and actual successor. Resolution includes predicted and resolved directions, successor and execute timestamp. Every 4,096 events and at termination it also samples canonical TAGE histories, tables, checkpoints, replay records and scratch. The terminal snapshot precedes the report. Field hashing excludes addresses, padding and hash-map bucket order. The baseline uses its original seed in the state column because its historical layout differs. [Instrumentation](tests/integration_probe.h) · [Field serializer](tests/tage_digest.h)

For every enabled decode, the probe compares the architectural seed at entry and return. It also compares the complete candidate digest on the first and every 2,048th call. This samples the most expensive state, while checking the seed on every call. The same probe runs around real core-directed prefetch walks. A different branch timing, prediction or final state after different requests and cache effects may follow legitimate execution changes. A changed seed or architectural snapshot **across a synchronous decode-only callback** would demonstrate a direct escape independently of later timing. Unit fixtures check every operation in deliberately adversarial walks.

The verifier checks each instrumented stdout against the corresponding uninstrumented stdout, including all report fields. For an observer-only pair it requires byte equality of every shared report line, after removing exactly the eight checked/correct depth buckets and register freshness label that exist only in scoring mode. It also requires identical diagnostic stderr, including stream and complete state samples. Every real sample with B-Fetch enabled must reach a nonzero issue count. Across the old and corrected source, the table reports changed results as observed, without imposing equivalence on legitimately changed predictor semantics. `CondDirect` uses the full trace's conditional branch denominator. [Verifier](tests/integration_verify.py)

## Allocator and memory diagnostics

On the first 10,000 FP instructions, two fresh processes at each glibc `MALLOC_PERTURB_` value 0, 85 and 170 gave the same prediction, training and state digest stream with core-directed actual prefetching. Their complete stdout agreed within each pair. Cross-fill stdout differed on the aggregate `CycWP` line alone, which read 0, 12297829382473034410 and 6148914691236517205, respectively. The user-assigned Task 3A owns initialization of that simulator report field. [Raw runs](evidence/integration/heap.json.gz) · [State comparisons](evidence/integration/heap.txt) · [Starting constructor](https://github.com/Aidan-Liaw/ece752-bfetch/blob/0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb/cbp2025/lib/uarchsim.cc#L42)

A separate Memcheck 3.24 run with origins enabled on the same prefix selected oracle, shadow mode 2 and perfect penalties. It reported three errors in three contexts. Each stack ends at `uarchsim_t::output()` through `printf`, with allocation in `main`. No error stack came through prediction, lookahead, training or state hashing. Input and heap-pattern comparisons independently localized the varying report field. The full report, origin stacks and diagnostic stream are preserved. [Memcheck, stdout and stderr](evidence/integration/memcheck.json.gz)

```bash
valgrind --tool=memcheck --num-callers=16 --track-origins=yes --leak-check=no \
    --log-file="$out/mem.log" "$s/candidate/diagnostic" -b -N -B oracle \
    -K brtc=4096,mht=2048,width=4,probe=64,shadow=2 "$s/heap/fp10k.gz" \
    > "$out/mem.stdout" 2> "$out/mem.stderr"
```

The recorded run used the private Valgrind executable and corresponding glibc loader paths in the raw log. The ordinary native matrix used the host loader. The exact binary identities and all normal command lines are in each archive. The checks exercise predictor-state isolation under the existing simulator's trace and callback contract. They cannot establish physical cycle accuracy or time-ordered cache and feedback scheduling.
