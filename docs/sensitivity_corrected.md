# Sensitivity on the corrected simulator

The [corrected study](corrected_study.md) measured B-Fetch at one setting: the paper's confidence threshold of 0.75, a 4096-entry BrTC, a 2048-entry MHT and unlimited main memory bandwidth. This note changes one of these at a time and leaves everything else as it was. Its first table has the numbers of the sensitivity slide in our talk.

1. **The answer stays the same.** In every setting the tournament predictor, TAGE-SC-L and RUNLTS gain within 0.24 points of each other, and the oracle stays ahead of them. Of the 24 paired comparisons between them, 3 have a 95% interval that excludes zero, by less than 0.02 points. RUNLTS wins one of them and the tournament predictor wins two.
2. **A lower threshold helps a little.** At 0.5 the walks get about twice as long at almost the same accuracy, and the gains rise by 0.2 to 0.5 points. Most of that comes from infra_8 and infra_5. Without the three large traces, the lower thresholds add about 0.1 points at most. We saw this after the runs, so the main study keeps the paper's 0.75.
3. **The paper's small tables only cost the oracle.** Its walks fall from 17.5 to 7.8 branches, because 84% of them instead of 56% end where the BrTC has no entry. Its gain falls from 3.69% to 3.40%. The 95% interval of that change includes zero, since infra_8 loses 14% and web_21 gains 16%. The real predictors change by less than 0.1 points, because low confidence already ends most of their walks early.
4. **Slow memory hurts B-Fetch, and the oracle most.** At one block every 20 cycles the oracle's gain falls to 2.49% and that of the real predictors to between 2.03% and 2.19%. The stride prefetcher still gains 2.19%, so B-Fetch with a real predictor no longer beats it. Without the three large traces B-Fetch gains about nothing there.
5. **With slow memory some traces lose.** In the main run no trace is more than 1% slower than without prefetching. At 20 cycles per block, 30 traces are more than 1% slower with the oracle and 6 to 12 with the real predictors. The worst is int_20, 5.8% slower with the oracle.

## Setup

| Item | Value |
|---|---|
| Binaries | Those of the corrected study, with no code change. `bin/cbp_corrected` has SHA-256 `1cef5c351c589dc7f1b347a24836999b4bbd06046246906a242635f66f594da8` and `bin/cbp_runlts_corrected` has `c49830939447eb266db0579264f47e503569b32e4d99420ebefacbd4e7305d74` |
| Source and toolchain | As in the [corrected study](corrected_study.md#setup) |
| Commands | `TRACES=/proj/traces bash scripts/run_sens_corrected.sh 28` in the Docker image, then `python3 scripts/sens_corrected_summary.py` |
| Core and B-Fetch | As in the corrected study: perfect branch prediction with `-b`, stride prefetching off with `-N` except in the stride runs, `ideal_disjoint` memory disambiguation, `-K brtc=4096,mht=2048,width=4`, the paper's per-load filter with no probe, confidence threshold 0.75, depth limit 32. The next three rows change one of these at a time |
| Confidence threshold | `-C 0.5`, `-C 0.6` and `-C 0.9`. The oracle has no runs here, because its confidence never falls below a threshold |
| Table sizes | `brtc=256,mht=128`, which are the paper's, and `brtc=1024,mht=512` |
| Memory bandwidth | `-W 10` and `-W 20`, at most one 128-byte L3 block from main memory every 10 or 20 cycles. As an estimate, at 4 GHz, a clock the simulator does not set, that is 51 and 26 GB/s |
| Baselines | `nopf`, `stride`, `bf_oracle`, `bf_tourn`, `bf_tage` and `bf_runlts` of the corrected study, in `results/corrected/ideal_disjoint`. They are the main run in every table. No prefetching and stride are rerun at each bandwidth |
| Cohort | The 105 CBP2025 training traces, with their SHA-256 in `results/rbias/traces.sha256`. The three large traces are infra_8, infra_5 and int_22, where the oracle gains at least 50% in the main run |
| Metric | Gain is the geometric mean of IPC against no prefetching at the same bandwidth, minus 1 |
| Randomness | The predictors start from fixed seeds, and repeated runs agree. Intervals resample traces 10,000 times with seed 1 |
| Logs | `results/sens_corrected/<setting>_<predictor>/<category>/<trace>.log`, summarized in `results/sens_corrected/summary.txt` |

The binaries are not in git.

## Results

### Gain over no prefetching, 105 traces

| Setting | Oracle | Tournament | TAGE-SC-L | RUNLTS | Stride |
|---|---:|---:|---:|---:|---:|
| Main run | 3.69% | 2.62% | 2.59% | 2.71% | 2.25% |
| Threshold 0.5 | | 3.10% | 2.86% | 2.93% | |
| Threshold 0.6 | | 2.97% | 2.83% | 2.91% | |
| Threshold 0.9 | | 2.45% | 2.45% | 2.48% | |
| Tables 256/128, the paper's | 3.40% | 2.60% | 2.66% | 2.70% | |
| Tables 1024/512 | 3.62% | 2.58% | 2.61% | 2.66% | |
| 10 cycles per L3 block | 3.32% | 2.56% | 2.45% | 2.49% | 2.24% |
| 20 cycles per L3 block | 2.49% | 2.19% | 2.03% | 2.08% | 2.19% |

### The same without the three large traces

| Setting | Oracle | Tournament | TAGE-SC-L | RUNLTS | Stride |
|---|---:|---:|---:|---:|---:|
| Main run | 0.81% | 0.47% | 0.46% | 0.48% | 1.21% |
| Threshold 0.5 | | 0.51% | 0.46% | 0.56% | |
| Threshold 0.6 | | 0.58% | 0.50% | 0.51% | |
| Threshold 0.9 | | 0.44% | 0.35% | 0.43% | |
| Tables 256/128, the paper's | 0.78% | 0.45% | 0.48% | 0.48% | |
| Tables 1024/512 | 0.79% | 0.46% | 0.41% | 0.47% | |
| 10 cycles per L3 block | 0.46% | 0.42% | 0.31% | 0.30% | 1.21% |
| 20 cycles per L3 block | -0.25% | 0.11% | -0.04% | -0.05% | 1.18% |

### How far the walks go

Each cell has the average walk length in branches and the share of walks that end on a BrTC miss. Both are means over the 105 traces. Limited bandwidth barely changes either.

| Setting | Oracle | Tournament | TAGE-SC-L | RUNLTS |
|---|---:|---:|---:|---:|
| Main run | 17.5, 56% | 2.2, 10% | 3.5, 11% | 3.9, 12% |
| Threshold 0.5 | | 4.4, 26% | 7.0, 20% | 7.7, 20% |
| Threshold 0.6 | | 3.5, 20% | 5.5, 16% | 6.1, 17% |
| Threshold 0.9 | | 1.1, 4% | 1.8, 6% | 2.1, 7% |
| Tables 256/128, the paper's | 7.8, 84% | 1.9, 32% | 2.8, 39% | 3.0, 41% |
| Tables 1024/512 | 12.1, 73% | 2.1, 18% | 3.2, 22% | 3.5, 24% |

### What slow memory does

The limit itself is mild. Without prefetching it costs the core 0.4% at 10 cycles per block and 1.5% at 20. B-Fetch suffers more, because it adds memory requests that the program would not make by itself. The stride prefetcher adds almost none and keeps its gain.

| At 20 cycles per block | Oracle | Tournament | TAGE-SC-L | RUNLTS | Stride |
|---|---:|---:|---:|---:|---:|
| Memory requests against no prefetching, all traces pooled | +16.4% | +10.4% | +12.0% | +12.3% | +0.9% |
| Traces more than 1% faster | 12 | 13 | 12 | 12 | 28 |
| Traces more than 1% slower | 30 | 6 | 11 | 12 | 0 |
| Memory requests on those slower traces, median | +72% | +49% | +57% | +56% | |
| Slowest trace | int_20, -5.8% | web_22, -1.6% | int_20, -2.0% | int_20, -2.3% | int_24, 0.0% |

At 10 cycles per block 7 traces are more than 1% slower with the oracle and none with the real predictors. Outside the bandwidth runs only the oracle with smaller tables crosses that line, on web_2 and web_8, by less than 0.1 points.

The oracle leads the best real predictor by 0.29% at 20 cycles per block, with a 95% interval of -0.46% to 1.37%. The same comparison gives 0.96% in the main run, with an interval of 0.23% to 1.99%. Against the stride prefetcher, every comparison has an interval that includes zero, in the main run too.

## Checks

- All 3045 runs finished and none failed. `sens_corrected_summary.py` reads every log back. Each one prints the settings its folder stands for and the instruction count of the main run.
- Repeating fp_1, int_21 and web_21 in all 29 configurations gives the same logs byte for byte, 87 of 87. We have not repeated the other traces.
- Writing the default threshold out as `-C 0.75` gives the logs of the main run for the three real predictors on these traces, 9 of 9. So the main run is the 0.75 point of the threshold sweep.
- Both binaries have the SHA-256 recorded in the corrected study, and all 105 traces match `results/rbias/traces.sha256`.

## Not done and open questions

1. **Settings change one at a time.** A lower threshold sends more prefetches, so it may not help when memory is slow. We have not run the two together.
2. **The memory limit is simple.** It counts only blocks read from main memory. The model has no write-backs, and a demand miss waits behind earlier prefetches. A memory controller that serves demand misses first would probably hurt B-Fetch less.
3. **One machine only.** Everything ran with `ideal_disjoint` memory disambiguation, without the probe and without projected registers.
4. **The large traces move the averages.** infra_8 and infra_5 cause most of the gain from a lower threshold and most of what the oracle loses with smaller tables. The bandwidth results barely depend on them. They cause at most 19% of what B-Fetch loses there.
5. **web_21 is unexplained.** With the paper's tables the oracle's walks there fall from 13.1 to 4.7 branches, and its gain rises from 5.9% to 22.9%. We have not traced why shorter walks help.
