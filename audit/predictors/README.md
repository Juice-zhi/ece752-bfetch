# Predictor correctness and repeatability

All fresh tests here are local Linux x86-64 diagnostics. The full-trace experiments use the **bundled samples**. The 10,000-instruction prefixes copy complete input records from those same compressed traces. No result here measures the original 105-trace training population. Code references use the complete evidence checkpoint `2e66acc75fe64261ed25cd164c0432658b31a84f`. The relevant predictor sources, simulator constructor and frozen v5 executable already existed at the original baseline.

## High severity — frozen RUNLTS consumes undefined predictor state

The frozen executable contains symbols for the adapted lookahead interface. Its SHA-256 is `a2586fbf6da34759d408a03d2a2da22ea490987aa13e919f229447d5ed892378`. Both this executable and the FP compressed input (`2bb41fdbd05e67c4f2cc40edfab9a963d2d1c101b4492e7771bb5cc085d2ce2c`) matched the original experiment manifests. Git history of all fetched refs contains no path under `cbp2025/predictors/`. The top-level simulator Makefile requires modified RUNLTS sources at lines 53–61. The executable can establish behavior of the old binary only. The official workshop page links the upstream `submission_44-Koizumi.zip`. The public file view displayed a sign-in screen, and both direct Drive download endpoints returned HTTP 403 from this execution environment. The workshop submission predates the project's custom lookahead adapter. Continuing with verified frozen symbols and the checked-in TAGE implementation preserves the distinction between upstream and project code. [Workshop program](https://ericrotenberg.wordpress.ncsu.edu/cbp2025-workshop-program/) · [Original submission link](https://drive.google.com/file/d/1VcjlfeyKgEqgwvUhXWGCeT4Nul8oGlkO/view?usp=sharing)

**Fresh whole-process repeat evidence.** Eight ordinary FP launches at core/period zero split 4:4 between the two historical complete stdout reports. At period 64, all four fresh launches agreed (1,106 conditional misses and 19,066 issues) although the two historical launches had disagreed. The three no-prefetch repeats agreed on 1,081 misses. Two tournament and two oracle runs each varied in fetch counters even when their independent predictor family and flags were held constant. Within each pair B-Fetch issue and simulated cycle totals agreed. Broader glibc allocator perturbation at 85 and 170, three repeats each, selected different predictor outcomes. It also affects the historical simulator's uninitialized reporting counters, making the subsequent single-allocation control essential. These frequencies describe this collection, without estimating a population probability. [25 individual launches, command lines, complete stdout and stderr](frozen-repeat.json.gz)

**Memory diagnostics.** Valgrind 3.24.0 Memcheck on the initial 10,000 FP instructions traced undefined table-index data to heap storage allocated in `CBP2025_RUNLTS::setup()`. The first fetch-time report shows a conditional jump in `nRUNLTS::RUNLTS::predict_using_given_hist`, with the call chain through `CBP2025_RUNLTS::predict`, `bp_t::predict`, and `uarchsim_t::step`. With B-Fetch enabled the same origin also reaches the call from `BFetch::run_lookahead`. In the unstripped frozen ELF the setup call at 0x51d50 allocates 0x61a8 (25,000) bytes. It constructs a shared-pointer allocation for the RUNLTS object. Conditional branches at 0x4ea00/0x4e983 and the indexed statistical-corrector table read at 0x4e989 consume undefined-derived indices. These addresses are binary-relative. Exact C++ member names require the project sources or matching DWARF.

| Frozen v5, stride off and perfect core | Instructions | Memcheck errors / contexts | Contexts with origin in RUNLTS setup |
|---|---:|---:|---:|
| B-Fetch off | 10,000 | 884 / 51 | 36 |
| Core lookahead, period 0 | 10,000 | 1,837 / 156 | 42 |

Other contexts trace to the separate simulator allocation in `main`, including cache/output formatting in the old executable. Counts depend on tool, options and runtime. No-prefetch counts that repeat across invocations still consume undefined predictor values. Successful ASan/UBSan checks cannot establish initialization of all predictor inputs. The frozen binary's changing fetch misprediction counts alone do not entail changing simulated cycles under `-b`, which ignores fetch mispredictions. Lookahead still changes issued addresses and the traffic/timing exposure.

**Controls and causation.** The period sequencer has no random input. The simulator's `rand_r` branch for fractional misprediction correction is gated by `MISP_REDUCTION_PERC != 0` in `cbp2025/lib/bp.cc:94–96`, default zero in `parameters.cc:95`. Errors occur with retry and B-Fetch both disabled. Test processes are sequential, use the same compressed input and binary, and start with empty modeled state. ASLR is enabled (kernel setting 2). Process-local disabling with `setarch x86_64 -R true` was denied by this host. The diagnosis does not depend on disabling ASLR.

The allocation-fill intervention changes only the pre-construction bytes of each matching 25,000-byte scalar C++ allocation. Its runtime counter checks there was exactly one match per process. It leaves the checked-in binary intact. These byte patterns define diagnostic initial states. The project sources must supply the intended reset values.

| Full FP under controlled fill | Conditional misses | Walks | B-Fetch issues | Cycles | Complete stdout SHA-256 |
|---|---:|---:|---:|---:|---|
| All bytes zero, each of two launches | 1,080 | 26,293 | 23,457 | 156,580 | `6c11e90213b725f345ba13f546414025f07eefec06d57356df374d5f32056908` |
| Every byte 0x01, each of two launches | 1,106 | 26,109 | 18,553 | 156,580 | `793eebc43541c5ce096279aae5a02ecf7c09e0e0f37b9c8aa7e03bd45642fbb8` |
| Zero except allocation byte 17 set to one | 1,107 | 26,081 | 18,445 | 156,580 | `7d97d36852d3889e088229331819abed19d6b0754f5be6231f052495b2636184` |

In the **no-B-Fetch** control, all-zero versus uniform 0x01 initialization alone produced 1,081 versus 1,105 fetch mispredictions (two identical results per arm), while the simulated cycle count stayed at 156,854. This directly contradicts a broad predictor-accuracy guarantee for no-prefetch solely from same-process-configuration repeat checks.

**Does it change performance under perfect core prediction?** At period 64 and `-W 20`, on the same full FP trace, the selective 0x00 and 0x01 fills yielded 158,056 and 158,137 cycles respectively (two identical full stdout reports per arm). B-Fetch issues changed from 22,489 to 20,509 and fetch misses from 1,068 to 1,124. A 10k prefix under the same finite bandwidth changed traffic (386 versus 401 issues) with equal cycles (10,146). Perfect fetch suppresses the direct branch penalty. The lookahead traffic path still transmits initialization differences into simulated IPC. This is a controlled change in initial predictor bytes. It does not quantify natural-run variability on other traces.

The first two entire reports match the two archived period-zero FP outputs. With one selected byte varied at pre-construction, the first 10,000-instruction report matched the uniform 0x01 output in full (55→52 conditional misses, 375→387 B-Fetch issues). The isolated byte produced a third outcome on the full sample. This locates a sufficient perturbation and establishes that initialization affects realistic branch and traffic measurements. The two natural modes do not bound possible configurations. Member names, the intended initial state, and the effects of future fixes across other traces remain open. [Range-reduction runs](allocation-range.json.gz)

## High severity — TAGE lookahead advances a shared predictor RNG

The lookahead interface claims a private history and no training in `lib/core_lookahead.h:2–4`. The adapter stores private `hist` (`cond_branch_predictor_interface.cc:25–35`). On a conditional walk, however, `cbp2016_tage_sc_l.h:1142,1176` invokes `loopupdate`, which can call `MYRANDOM` on a valid loop hit even with allocation disabled (line 1692). `MYRANDOM` mutates process-global `Seed` using the active fetch history (278, 881–889). Normal tagged-table allocation also consumes this RNG (1411–1425). The calls are deterministic for defined, repeated inputs. A deterministic comparison can therefore reproduce the same interference every time.

A constructed high-confidence loop entry exercised the public lookahead operations. Its output was `valid=1 dir=0 loop=0 tage=0 fetch_iter_before=1 fetch_iter_after=1 seed_before=0 seed_after=8589934594`. The private loop update preserved the fetch history entry and changed the shared RNG. Both the supposedly observational shadow path and core-driven lookahead call the same `core->push` in `lib/bfetch.h:716–717`. The real fetch prediction follows the host-side lookahead walk in `lib/uarchsim.cc:825–829`. This side effect predates the audited implementation. It qualifies any interpretation of a strictly read-only predictor, even when aggregate IPC matches.

**Whole-simulator witness.** A 14,913-instruction encoded trace runs 180 iterations of a fixed counted loop, then adds a deterministic conditional choice to the exit for another 220 iterations. There are 5,020 actual conditional branches, no data accesses and no prefetch requests. The unmodified simulator reports 130 fetch mispredictions in oracle mode with shadow off, and **136** with scoring enabled. Both took 5,022 simulated cycles and launched 629 oracle walks. In a source-intervention build that saves and restores only `Seed` across each private push, both measured 130. It counted 7,292 prevented RNG changes in the shadow case. In core-driven lookahead the same change moved fetch mispredictions from 128 to 130 and walks from 1,774 to 1,796 (7,250 prevented RNG changes). This gives a causal witness for both shadow contamination and actual lookahead behavior. It makes no claim of workload IPC impact.

Two synthetic controls distinguish activity from measured effect. On the pure loop the private shadow history tried to advance the RNG 16,877 times yet neither build changed the total of 14 fetch misses. With the mixed exit from the first iteration, it advanced zero times and both reported 209 misses. Both outcomes would look reproducible. [Encoded-trace generator](loop_trace.py) · [Source intervention](seed_ab.py) · [Complete synthetic reports](loop-reports.json.gz)

**Full bundled-trace intervention.** At period 64, the FP core case attempted 182 private RNG advances. Isolating them changed fetch misses from 1,167 to 1,172 and B-Fetch issues from 21,682 to 21,688. Fifty-six stdout lines differed, including L1 prefetch misses (1,142→1,132), while both runs took 156,792 cycles. The integer core case attempted 107 advances and had identical full stdout (268 fetch misses, 57,397 issues, 315,316 cycles). The oracle cases on both bundled traces, shadow on and off, attempted zero advances and had identical stock/intervention stdout within each configuration. This explains why a deterministic regression or a sample-only shadow toggle can miss a real interference mechanism. [Baseline and source-intervention reports](seed-ab.json.gz)

## Medium severity — wrong-path cycles read uninitialized state

`uarchsim.h:177` declares `cycles_on_wrong_path`. The constructor at `uarchsim.cc:42–113` leaves it uninitialized, a misprediction adds to it at line 838, and `output()` prints it unconditionally at line 988. The independent per-epoch BP vector is initialized explicitly in `bp.cc:198`. In the revised binary with perfect branch prediction and 10,000 FP instructions, the top-level `CycWP` output was 0, 12,297,829,382,473,034,410 and 6,148,914,691,236,517,205 for glibc `MALLOC_PERTURB_` values 0, 85 and 170 respectively. Only that line differed in the native reports across those three perturbations. A perfect-core `CycWP` observation should always equal zero. This affects the reported statistic and any byte-level equivalence assertion that includes it. No source path feeds this statistic back into timing. As a surgical control, we added `cycles_on_wrong_path = 0;` immediately before the constructor's `num_inst = 0;` in a scratch build, forced relinking and repeated the tests. Memcheck reported **0 errors from 0 contexts** for both the core and B-Fetch-off 10k cases. Perfect-core stdout under all three allocator fills became byte-identical (SHA-256 `f795a6f6d77b35b215bd89879125494b165773a1a0f35242a0835a9d3f427bc7`).

## Correction and acceptance criteria

1. Obtain the exact modified RUNLTS source for both builds, record its identity, initialize the complete predictor history/RNG/register/bias state according to its design, and check the code corresponding to the setup allocation and statistical-corrector index. Enforce equal predicted directions and architectural counters under repeated fresh processes and allocator perturbation. Repeat Memcheck with allocation origins on both fetch and lookahead, including B-Fetch off. A zero-fill preload or a fortunate default allocator result is insufficient evidence of a source repair.
2. Make TAGE lookahead independent by construction. Give the walk private predictor temporaries, loop state and RNG state at entry with explicit advancement rules. Check `core->begin/predict/push` and shadow scoring against a fetch-state digest, then compare fetch and shadow results in a separate score-only equivalent observer. Include phased-loop and representative real-trace checks. The diagnostic save/restore around each push isolates the cause. A production policy must specify whether subsequent private pushes consume a continuing private RNG stream.
3. Initialize the simulator's aggregate wrong-path cycle member to zero. Compare it with per-epoch totals in both perfect and realistic fetch modes. Rerun full reports and Memcheck after correcting the state.
4. Keep RUNLTS observations out of performance or predictor-ranking decisions until the rebuilt predictor passes these checks. The frozen results and hardware-agnostic TAGE sample comparisons cannot certify revised RUNLTS compatibility.

## Reproduction and raw data

To check stored report identities and controls without running simulations, execute `python3 audit/predictors/check_evidence.py` from the repo root. Run the following experiments from a checkout of this audit branch on x86-64 Linux. Give each command its own unused scratch path. Use the native build instructions in the main report to produce a clean, normal-optimization `cbp2025/cbp`. Source test interventions build separate executables. No predictor fix is applied to the reviewed implementation.

```bash
p=audit/predictors
scratch=$(mktemp -d)
python3 "$p/repeat.py" "$scratch/frozen-repeat.json.gz"
bash "$p/fill.sh" "$scratch/fill"
for byte in 0 1; do
  LD_PRELOAD="$scratch/fill/allocation_fill.so" AUDIT_FILL=$byte bin/cbp_runlts_v5 \
    -b -N -B core -K brtc=4096,mht=2048,width=4,probe=64 -W 20 \
    cbp2025/sample_traces/fp/sample_fp_trace.gz
done
python3 "$p/localize.py" "$scratch/isolate-byte"
bash "$p/memcheck.sh" cbp2025/cbp "$scratch/memcheck"
g++ -std=c++17 -O2 -Icbp2025 "$p/shadow_seed.cc" -o "$scratch/seed"
"$scratch/seed"
python3 "$p/seed_ab.py" cbp2025/cbp "$scratch/seed-ab"
for trace in loop mixed phased; do
  python3 "$p/loop_trace.py" "$scratch/$trace.gz" "$trace"
  for mode_shadow in oracle-0 oracle-1 core-0; do
    for binary in cbp2025/cbp "$scratch/seed-ab/cbp2025/cbp"; do
      "$binary" -b -N -B "${mode_shadow%-*}" \
        -K "brtc=4096,mht=2048,width=4,probe=64,shadow=${mode_shadow#*-}" "$scratch/$trace.gz"
    done
  done
done
```

The [diagnostics records](diagnostics.json.gz) store stdout, stderr and Memcheck reports by experiment. In a standard Valgrind installation `memcheck.sh` uses the system loader and debug symbols. The audit used Debian 13 x86-64, kernel 6.18.57, GCC 14.2.0 and the host's glibc 2.41-12+deb13u4 for ordinary native runs. The host had no Valgrind or matching loader debug symbols. For Memcheck only, Debian packages `valgrind_3.24.0-3_amd64`, `libc6_2.41-12+deb13u5_amd64` and `libc6-dbg_2.41-12+deb13u5_amd64` were extracted under a private directory using `dpkg-deb -x`. Copy the loader's matching build-ID debug file into a sibling `.debug/` directory under its original basename. Set `VALGRIND_LIB` to the extracted `usr/libexec/valgrind`, `VALGRIND` to its `usr/bin/valgrind`, `AUDIT_LOADER` to its `usr/lib/x86_64-linux-gnu/ld-linux-x86-64.so.2`, and `AUDIT_LIBRARY_PATH` to that loader's directory. The ordinary native and initializer-intervention results use the original host runtime independently of Memcheck. Package SHA-256 values in the order Valgrind / libc6 / debug are `0359e30820ccee7ee5c8d4c951ca276e3978b18f157d71bd77981de05b344907`, `b59b0625cd1a791375d40dab23a4d5d3d0641e3d0a773501becdc3725b7f99cf` and `d382b1f72fc0089aeeea8efe7db4719a436ce65cb6ce7f096e9c799d32ead275`.

Fresh ASan plus UBSan tests used the following configuration. The full FP run exercised 330 issued retries and measured 156,792 cycles and 1,167 conditional misses. Both 10k FP (core with perfect fetch) and 10k INT (default and core, realistic branch penalties and stride) completed. The four runs emitted no sanitizer diagnostics. Leak detection was disabled because the simulator retains allocations at process exit. Memcheck independently reported exactly three native undefined-value formatting contexts in each FP prefix run (B-Fetch off and core). All three led to the aggregate wrong-path cycle print. The tests cover neither all undefined behavior nor modified RUNLTS source.

```bash
mkdir "$scratch/san"
git archive 2e66acc75fe64261ed25cd164c0432658b31a84f cbp2025 | tar -x -C "$scratch/san"
make -C "$scratch/san/cbp2025" -j1 cbp OPT='-O1 -g1 -fsanitize=undefined,address -fno-omit-frame-pointer'
export ASAN_OPTIONS=detect_leaks=0 UBSAN_OPTIONS=print_stacktrace=1
bin="$scratch/san/cbp2025/cbp"
fp=cbp2025/sample_traces/fp/sample_fp_trace.gz
int=cbp2025/sample_traces/int/sample_int_trace.gz
python3 "$p/trace_prefix.py" "$fp" 10000 "$scratch/fp10k.gz"
python3 "$p/trace_prefix.py" "$int" 10000 "$scratch/int10k.gz"
"$bin" -b -N -B core -K brtc=4096,mht=2048,width=4,probe=64 "$fp"
"$bin" -b -N -B core -K brtc=4096,mht=2048,width=4,probe=64 "$scratch/fp10k.gz"
"$bin" "$scratch/int10k.gz"
"$bin" -B core -K brtc=4096,mht=2048,width=4,probe=64 "$scratch/int10k.gz"
for fill in 0 85 170; do
  MALLOC_PERTURB_=$fill cbp2025/cbp -b -N -B core -K brtc=4096,mht=2048,width=4,probe=64 \
    "$scratch/fp10k.gz" > "$scratch/cycwp-$fill.out"
done
diff -U0 "$scratch/cycwp-0.out" "$scratch/cycwp-85.out"
```
