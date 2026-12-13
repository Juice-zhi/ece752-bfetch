# B-Fetch on the corrected simulator

The main study, v5, ran on the original CBP2025 timing model. The correctness work merged into `main` at `ec54ca3` replaced that model with chronological timing, absolute-cycle cache requests and a set of other fixes. This note repeats the v5 comparison on the corrected simulator: no prefetching, and B-Fetch driven by the oracle, the tournament predictor, TAGE-SC-L and RUNLTS, on all 105 training traces.

## Fixes needed first

1. **Build.** The corrected simulator links OpenSSL's libcrypto, and the Docker image had neither `libssl-dev` nor `pkg-config`. Both are now installed. Debian 12 with g++ 12.2 builds it, so the image stays on bookworm.
2. **Trace reader.** The strict reader in `main` rejected a load that writes two vector pieces from a single byte. It stopped int_11 after 298 instructions and int_3, fp_3, fp_4 and media_1 later on. Every piece of such a load now reads the whole access, which is what the CBP2025 reader does. Traces without such loads take the same code path as before.
3. **RUNLTS source.** It was never committed, because the ignore rule meant for the downloaded release also matched `cbp2025/predictors/runlts/`. It is restored and ported to the new lookahead interface. RUNLTS keeps a history checkpoint for every predicted branch and recomputes its lookup state from that checkpoint when it trains, and its history update reads only the history it advances. `main` added the same replay to TAGE-SC-L as `train_checkpoint`, so RUNLTS needs no change for the resolved-prefix callback order.
4. **RUNLTS initialization.** RUNLTS read three fields before writing them, which made B-Fetch runs differ between launches of one binary. They now start at zero. See [the design notes](bfetch_design.md#fixed-runlts-read-uninitialized-memory).

## Setup

| Item | Value |
|---|---|
| Source | `main` at `ec54ca391fe7ef34e36df5ffeffaf74f789f8993` plus the four fixes |
| TAGE-SC-L binary | `bin/cbp_corrected`, SHA-256 `1cef5c351c589dc7f1b347a24836999b4bbd06046246906a242635f66f594da8` |
| RUNLTS binary | `bin/cbp_runlts_corrected`, SHA-256 `c49830939447eb266db0579264f47e503569b32e4d99420ebefacbd4e7305d74` |
| Earlier binary | Runs that finished before the reader fix came from `bin/cbp_corrected_unfixed_reader`, SHA-256 `339839a9a1472112bf75d4e5d21642acd658a88c2c9b4766f7737dabb75b6e36`. It differs only in `trace_reader.h`, and on every trace it accepts both binaries take the same code path. Its five failures were rerun with `bin/cbp_corrected` |
| Toolchain | Debian 12.15, g++ 12.2.0-14+deb12u1, libssl-dev 3.0.22-1~deb12u2, zlib1g-dev 1.2.13 |
| Command | `TRACES=/proj/traces bash scripts/run_corrected.sh 28` in the Docker image, then `python3 scripts/corrected_summary.py` |
| Core | perfect branch prediction with `-b`, the core predictor still trains, stride prefetching off with `-N` |
| B-Fetch | `-K brtc=4096,mht=2048,width=4`, the paper's per-load filter with no probe, confidence threshold 0.75, depth limit 32, as in v5 |
| Memory disambiguation | `ideal_disjoint` for the main results, because CBP2025 documents oracle disambiguation. The default `conservative` is also run for no prefetching, the oracle, TAGE-SC-L and RUNLTS |
| Other runs | Under `ideal_disjoint`: the stride prefetcher, a perfect data cache, and B-Fetch with `probe=64` or `projected_reg=1` for the oracle and TAGE-SC-L |
| Core history | `resolved-prefix`, the default and the only policy `main` accepts with a core-driven lookahead |
| B-Fetch training | `retirement`, the default |
| Runner | The legacy command line, not the campaign runner. With `ideal_disjoint` its settings equal the campaign defaults in `cbp2025/lib/campaign.cc` with `retry_period` 0 |
| Cohort | the 105 CBP2025 training traces. The focus set is every trace where the oracle gains at least 5% under the same disambiguation policy |
| Metric | kept = (IPC with a real predictor - IPC without prefetching) / (IPC with the oracle - IPC without prefetching), averaged over the focus set. Intervals resample focus traces 10,000 times with seed 1 |
| Logs | `results/corrected/<policy>/<configuration>/<category>/<trace>.log` |

The binaries are not in git. Rebuild them from this revision with the commands in [development.md](development.md#current-build).

## Results

### Main configuration, ideal_disjoint

| | Oracle | Tournament | TAGE-SC-L | RUNLTS |
|---|---:|---:|---:|---:|
| Geomean speedup, 105 traces | 3.69% | 2.62% | 2.59% | 2.71% |
| Share of the oracle's geomean gain | 100% | 71% | 70% | 73% |
| Geomean speedup without infra_5, infra_8 and int_22 | 0.81% | 0.47% | 0.46% | 0.48% |
| Share of the oracle's gain without them | 100% | 58% | 57% | 59% |
| Mean kept on the 9 focus traces | | 59% | 51% | 52% |
| 95% interval of that mean | | 38 to 83 | 29 to 76 | 32 to 71 |
| Median kept on the 9 focus traces | | 54% | 52% | 60% |
| Mean and median kept on the other 6 focus traces | | 55%, 42% | 42%, 28% | 43%, 41% |
| Lookahead accuracy, all traces | 100% | 85.0% | 91.7% | 93.1% |
| Average lookahead depth on the focus set, branches | 24.1 | 2.5 | 3.1 | 3.3 |
| v5 geomean speedup, 105 traces | 0.81% | 0.55% | 0.56% | 0.61% |
| v5 share of the oracle's geomean gain | 100% | 67% | 69% | 75% |
| v5 lookahead accuracy, all traces | 100% | 95.0% | 97.4% | 97.6% |

No configuration slows any trace by more than 1%.

| Focus trace | Oracle gain | Tournament kept | TAGE-SC-L kept | RUNLTS kept |
|---|---:|---:|---:|---:|
| fp_1 | 11.6% | 16% | 16% | 17% |
| infra_1 | 7.1% | 30% | 3% | 4% |
| infra_4 | 5.8% | 76% | 35% | 79% |
| infra_5 | 155.8% | 59% | 59% | 64% |
| infra_7 | 15.7% | 54% | 57% | 60% |
| infra_8 | 298.0% | 54% | 52% | 56% |
| int_21 | 5.8% | 20% | 21% | 22% |
| int_22 | 94.9% | 92% | 95% | 95% |
| web_21 | 5.9% | 132% | 120% | 75% |

1. **There is far more headroom, and three traces hold most of it.** The oracle gains 3.69% geomean against 0.81% in v5, and at least 5% on 9 traces instead of 5. infra_8 gains 298%, infra_5 156% and int_22 95%. On the other 102 traces the oracle gains 0.81%, the same as v5 on all 105. All three stay well below a perfect data cache. infra_5 and infra_8 reach 1.63 and 2.22 IPC with the oracle against 6.52 and 6.55 with a perfect data cache, and int_22 reaches 3.87 against 4.98.
2. **The change comes from the model, not the predictors.** The oracle shows it too. On infra_8 the corrected oracle issues 519,000 prefetches against 43,000 in v5, with a similar share of candidates at the right address, 26.5% against 27.7%. Its per-load filter drops 68% of candidates instead of 78%. One visible cause is the register read. The corrected engine keeps the youngest completed write of each register, as the paper's ARF does. v5 kept the last 32 writes fetched and found no usable value 5.5 million times on infra_8. We have not separated this from the other model changes.
3. **The three predictors cannot be told apart.** Each keeps 70% to 73% of the oracle's geomean gain, close to the 67% to 75% of v5, and 57% to 59% without the three large traces. On the focus set their means lie between 51% and 59%, with intervals about 45 points wide. RUNLTS keeps more than TAGE-SC-L on 8 of the 9 focus traces, but over all traces its speedup is only 0.11% higher, with a 95% interval of -0.01% to 0.26%. The largest gaps are infra_8 at 5.2%, infra_5 at 4.1% and infra_4 at 2.5% in favor of RUNLTS, and web_21 at 2.5% in favor of TAGE-SC-L.
4. **Every real predictor now looks ahead from an older history.** Under resolved-prefix history the fetch-time MPKI of TAGE-SC-L, averaged over traces, rises from 3.94 to 8.14 and that of RUNLTS from 3.49 to 6.98. Lookahead accuracy falls by 4.5 to 10 points. The tournament predictor falls the most, likely because it now trains at retirement, while v5 trained it at decode. On the v5 focus set the TAGE-SC-L lookahead stops after 2.5 branches on average instead of 8.5. Yet the tournament predictor keeps as much as the other two with a lookahead 6 to 8 points less accurate. So on these traces a better predictor does not buy a larger share of the oracle's gain.
5. **On the v5 focus set** the mean kept goes from 38%, 42% and 44% in v5 to 36%, 31% and 33% for the tournament predictor, TAGE-SC-L and RUNLTS.

Kept swings widely on traces with small gains. On web_21 the oracle gains 5.9%, and the tournament predictor and TAGE-SC-L beat it. Their walks stop after 2.1 and 3.6 branches against 13.1 for the oracle. They get about as many useful L1 prefetches, 4115 and 3791 against 3895, and fewer that are evicted unused, 11,983 and 12,520 against 14,885. RUNLTS gets only 3076 useful ones. So the median and the geomean share are steadier summaries than the mean.

### Conservative memory disambiguation

Under `conservative` no load may issue while an older store's address is unknown. Without prefetching the core then runs at 0.438 of its `ideal_disjoint` IPC, geomean over 105 traces. infra_2 falls to 0.045, because 96% of its loads issue past an unresolved store under `ideal_disjoint`.

| | Oracle | TAGE-SC-L | RUNLTS |
|---|---:|---:|---:|
| Geomean speedup, 105 traces | 5.27% | 4.15% | 4.32% |
| Share of the oracle's geomean gain | 100% | 79% | 82% |
| Mean kept on the 11 focus traces | | 80% | 79% |
| 95% interval of that mean | | 71 to 89 | 68 to 90 |
| Median kept on the 11 focus traces | | 84% | 85% |
| Lookahead accuracy on the focus set | | 89.8% | 90.8% |
| Average lookahead depth on the focus set, branches | 28.3 | 4.6 | 5.0 |

The oracle gains more here, at least 5% on 11 traces. The walks also get further ahead, and both predictors keep about 80% of its gain. The comparison of the predictors does not change. RUNLTS is 0.16% faster than TAGE-SC-L over all traces, with a 95% interval of -0.06% to 0.49%, and keeps 1.1 points less on the focus set, with an interval of -9.7 to +5.0. No configuration slows any trace by more than 1%.

### Other configurations, ideal_disjoint

| Configuration | Geomean speedup | Traces faster by more than 1% | Traces slower by more than 1% |
|---|---:|---:|---:|
| Perfect data cache | 37.95% | 100 | 1 |
| Stride prefetcher | 2.25% | 30 | 0 |
| B-Fetch, oracle, probe 64 | 4.90% | 41 | 25 |
| B-Fetch, TAGE-SC-L, probe 64 | 3.69% | 34 | 15 |
| B-Fetch, oracle, projected registers | 3.96% | 23 | 0 |
| B-Fetch, TAGE-SC-L, projected registers | 2.93% | 21 | 0 |

1. **The headroom is unchanged, but stride and B-Fetch swapped places.** A perfect data cache gains 37.95% geomean, against 37.88% in the historical model. The stride prefetcher now gains 2.25% against 5.82%, so B-Fetch beats it on geomean with any of the three predictors. The swap happens on the three large traces. On infra_8 stride gains 61% here and gained 224% before, while the B-Fetch oracle gains 298% here and gained 4.5% before. On the other 102 traces stride stays ahead, 1.21% against 0.46% for TAGE-SC-L. We have not looked into why stride lost so much.
2. **The probe raises the geomean but brings the slowdowns back.** `probe=64` lets one blocked candidate in 64 through the filter, which the paper does not do. It adds 1.17% geomean with the oracle and 1.07% with TAGE-SC-L, and 8.6% and 5.3% on the focus set. But it slows 25 and 15 traces by more than 1%, and infra_2 by 26% and 24%. The historical v1 and v2 runs, which also probed, slowed infra_2 by 23% to 28%. With the probe TAGE-SC-L keeps 75% of the oracle's geomean gain.
3. **The register projection helps a little.** `projected_reg=1`, merged in pull request 2, moves each register value along the predicted path by the change each block is learned to make. It adds 0.26% geomean with the oracle and 0.33% with TAGE-SC-L, and 2.3% and 3.4% on the focus set. It gains most on infra_8 and infra_5, up to 15%, and costs at most 1.9%, on fp_1 with the oracle. No trace ends up more than 1% slower than without prefetching. With it TAGE-SC-L keeps 74% of the oracle's geomean gain. Like the probe, it is not part of the paper.

## Checks

- Rebuilding both simulators from this revision with the commands in [development.md](development.md#current-build) reproduces `bin/cbp_corrected` and `bin/cbp_runlts_corrected` byte for byte.
- With and without the reader fix, int_13 gives identical logs byte for byte, both without prefetching and with B-Fetch driven by TAGE-SC-L. All five traces the strict reader rejected now run to the end.
- With the oracle driving B-Fetch, the RUNLTS and TAGE-SC-L builds give the same cycles on both samples. Only each predictor's own fetch-time counters differ.
- Shadow scoring with RUNLTS changes no statistic outside the shadow counters, so its lookahead is isolated from the core.
- After the initialization fix, 10 launches of RUNLTS with B-Fetch, 4 of them with different `MALLOC_PERTURB_` fills, give a single result on each sample. Runs without B-Fetch are unchanged by the fix.
- With the CBP2025 fetch-time history, ported RUNLTS makes 1138 and 265 conditional mispredictions on the FP and INT samples. The frozen v5 binary on the old model makes 1081 and 258.
- A perfect data cache bounds the oracle on 103 of 105 traces. On fp_12 and int_11 the oracle is 3.73% and 0.05% above it, because there the perfect data cache is itself 3.53% and 0.03% slower than no prefetching. See the open questions.
- Without prefetching, the corrected simulator's IPC is within 1% of the historical model on 56 traces, and the geomean ratio is 1.027. A perfect data cache gains 37.95% against 37.88% historically.
- The register projector's own test, `remediation/integration/tests/projected_bfetch_loop.cc`, builds and passes in this branch.
- All 1575 runs finished, none failed. `results/corrected/summary.txt` is the output of `corrected_summary.py`.
- **`remediation/simulator/regress.sh` passes on this branch.** We ran it step by step in the Docker image, with logs in `results/corrected/regress/`. The eight timing tests against `bin/cbp_corrected`, the retry tests, the scheduler and cache tests with their mutations, the cache cutoff test, the B-Fetch pipeline test with its mutations, the resolved-history test, the policy test and the record check all pass. After the reader fix the timing tests still reject a missing trace and three truncated ones.
- **Two environment problems needed workarounds.** The image has no git, so `git_shim.sh` answered the suite's git queries with values recorded by real git. GCC 12's ASan also keeps its allocator at a fixed address. Under the WSL2 kernel's 32-bit address randomization a PIE executable can land on it, and the binary then loops on `AddressSanitizer:DEADLYSIGNAL`. `components.py` hung that way in all five attempts, after zero to three of its four cases had passed. Rerun directly, the same binaries give the expected result in most launches. Built with `-no-pie` through `gxx_no_pie.sh`, `components.py` passed all four cases in each of three runs, 12 ASan launches without a hang.

## Not done and open questions

1. **History under a perfect core.** With `-b` the core never mispredicts, yet each predictor predicts from a history of resolved branches only, which roughly doubles its fetch-time MPKI. `main` rejects the CBP2025 fetch-time history when the core predictor drives the lookahead, so we could not measure how much of the drop in lookahead accuracy that history would restore.
2. **Three traces dominate.** infra_8, infra_5 and int_22 hold most of the headroom, so a mean over the focus set moves with them. We report the median, the geomean share and the results without them.
3. **The focus set is small.** With 9 traces the paired RUNLTS minus TAGE-SC-L difference in kept is +1.5 points, with a 95% interval of -13.7 to +15.9. A difference of 10 points between predictors would go unseen.
4. **The engine changes are not separated.** The register read, retirement training and the new timing and cache model all changed at once. We did not run them one at a time, so we cannot say how much of the new headroom each one causes.
5. **The RUNLTS walk ignores calls and returns.** As in v5, the walk passes calls and returns to RUNLTS as plain or indirect jumps, so its call stack feature does not move during a walk. We have not measured what that costs.
6. **RBias with projected register values was run later.** This study left RUNLTS's RBias with the register values from the start of each walk. [rbias_projection.md](rbias_projection.md) connects it to the register projector. Projecting every register makes 0.9% more lookahead mispredictions. Dropping the values of the registers the path may have changed makes 1.4% fewer. Neither makes B-Fetch faster. The 6% that the true values gave in v5 came almost entirely from fp_8.
7. **A perfect data cache is slower on fp_12.** It is 3.5% slower than no prefetching, although only 1288 of 23.5 million L1 accesses miss without it. With it, 59.2% of loads miss in the store queue instead of 56.1%. The historical model gave fp_12 2.1% more IPC with a perfect data cache. We have not traced the cause in the corrected core.
8. **Stride lost most of its gain.** The stride prefetcher gains 2.25% geomean against 5.82% in the historical model, and 61% on infra_8 against 224%. We have not examined why.
9. **The regression suite does not run in the image as it is.** `regress.sh` needs git, which the image lacks, and under WSL2 the ASan builds in `components.py` need `-no-pie` or another way around the allocator collision. We did not change either here.
10. **The sample regression script fails.** `scripts/check_sample_regression.py` predates the retry counters the corrected simulator prints, and its references come from the historical simulator. It needs new references before it can check this build.
