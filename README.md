# ECE/CS 752 project: B-Fetch with modern branch predictors

The integrated-correctness branch combines chronological CPU and cache timing, predictor isolation and manifest-driven campaigns. Sections marked historical describe the project on the original simulator. New experiments require a pinned plan and verification of the exact executable. [Integration record](remediation/integration/) · [Shared simulator](remediation/simulator/README.md) · [Campaign guide](remediation/campaign/README.md)

## Layout

| Folder | Contents |
|---|---|
| `cbp2025/` | CBP2025 simulator from github.com/ramisheikh/cbp2025 at commit 6074966, with our changes listed in `docs/bfetch_design.md` |
| `docker/` | `Dockerfile` for the build and run environment, image tag `cbp-dev` |
| `traces/` | The 105 CBP2025 training traces in `compress/ fp/ infra/ int/ media/ web/`, not in git. Download them from the official CBP2025 training-trace Google Drive folder linked on the CBP2025 page and unpack each category into `traces/` |
| `runlts/` | RUNLTS release and paper from the CBP2025 workshop page, not in git. The source we use is in `cbp2025/predictors/runlts/` |
| `scripts/` | Run, parse and summary scripts |
| `results/` | Simulator logs and CSV summaries |
| `bin/` | Frozen simulator binaries, one set per results folder |
| `docs/` | `bfetch_design.md` maps the paper to our code, `corrected_study.md`, `sensitivity_corrected.md` and `rbias_projection.md` report the results on the corrected simulator, `status_report.docx` is built from `status_report.json` |

## Setup

For the tested native build, sample regression, resource measurements, and UW deployment pilot, see the [development guide](docs/development.md).

The simulator needs Linux, g++, make, pkg-config, zlib and OpenSSL's libcrypto. On Windows we build and run it in Docker. `cbp` uses TAGE-SC-L as the core predictor and `cbp_runlts` uses RUNLTS.

```bash
docker build -t cbp-dev docker/
docker run --rm -v "$PWD:/proj" -w /proj/cbp2025 cbp-dev bash -c 'make clean && make -j8 cbp cbp_runlts'
```

From Git Bash on Windows, set `MSYS_NO_PATHCONV=1` and pass a Windows path to `-v`, for example `-v 'E:\ECE752-BFetch:/proj'`.

`make` does not relink `cbp` when only files in `lib/` change, so use `make clean && make` or delete `cbp` first.

## Main experiment on the corrected simulator

`scripts/run_corrected.sh` repeats the main experiment on the corrected simulator: no prefetching, and B-Fetch driven by the oracle, the tournament predictor, TAGE-SC-L and RUNLTS, on all 105 traces with the v5 B-Fetch settings. It runs `bin/cbp_corrected` and `bin/cbp_runlts_corrected`, copies of `cbp2025/cbp` and `cbp2025/cbp_runlts`. [corrected_study.md](docs/corrected_study.md) lists the fixes this needed, the setup, the checks and every number.

```bash
docker run --rm -v "$PWD:/proj" cbp-dev bash /proj/scripts/run_corrected.sh 28
python scripts/corrected_summary.py results/corrected
```

With oracle memory disambiguation, which CBP2025 documents:

- The oracle gains 3.69% geomean, against 0.81% in v5, and at least 5% on 9 traces instead of 5. Most of the rise comes from infra_8, infra_5 and int_22, which gain 298%, 156% and 95%. Without them the oracle gains 0.81%.
- The tournament predictor, TAGE-SC-L and RUNLTS keep 71%, 70% and 73% of the oracle's geomean gain, against 67%, 69% and 75% in v5. On the 9 focus traces they keep 59%, 51% and 52% on average, with 95% intervals about 45 points wide. RUNLTS beats TAGE-SC-L by 0.11% geomean, with an interval of -0.01% to 0.26%. A better predictor does not make B-Fetch measurably better here.
- No configuration slows any trace by more than 1%.

With the simulator's default `conservative` disambiguation the core is far slower, 0.44 of the IPC on geomean. The oracle gains 5.27%, TAGE-SC-L and RUNLTS keep 79% and 82% of that, and they still cannot be told apart.

Other configurations, with oracle disambiguation:

- A perfect data cache gains 37.95%, the same as in the historical model.
- The stride prefetcher gains 2.25% against 5.82% historically, so B-Fetch now beats it on geomean. The three large traces cause the swap.
- Letting one blocked candidate in 64 through the filter adds about 1.1% geomean, but 15 to 25 traces end up more than 1% slower than without prefetching.
- The register projection from pull request 2 adds about 0.3% geomean, and no trace ends up more than 1% slower than without prefetching.
- Projected register values for RUNLTS's RBias component do not help. RUNLTS makes 0.9% more mispredictions along the oracle's path with them. If RBias instead ignores every register the path may have changed, it makes 1.4% fewer, and 2.9% fewer at depth 16 to 31. Neither makes B-Fetch faster. [rbias_projection.md](docs/rbias_projection.md) has the details.
- Other confidence thresholds, smaller tables and limited memory bandwidth do not separate the three predictors. They stay within 0.24 points of each other and behind the oracle. At one L3 block every 20 cycles the oracle gains 2.49% and the real predictors about 2.1%, no more than the stride prefetcher, and 6 to 30 traces end up more than 1% slower than without prefetching. [sensitivity_corrected.md](docs/sensitivity_corrected.md) has the details.

## Our changes to the simulator

1. `lib/cbp.cc`: new flag `-N` turns off the L1D stride prefetcher. It is on by default and the original code had no way to disable it. `-P` is now a no-op.
2. `lib/uarchsim.cc`: with `-b`, the original code skipped the branch predictor entirely, and the bundled TAGE-SC-L then crashed with `std::out_of_range` at update time. The predictor is now always called and trained, and under `-b` the core just ignores its mispredictions. The log still reports the predictor's own mispredictions, which gives its accuracy with a perfect core. Runs without `-b` give exactly the same results as before.

Useful flags: `-b` perfect branch prediction, `-N` no prefetching, `-d` perfect data cache, `-D` cache sizes and latencies.

## Historical round 1: prefetching headroom under perfect branch prediction

Following the proposal feedback, the focus set is chosen by prefetching headroom alone, with perfect branch prediction.

```bash
python scripts/parse_logs.py results/round1 results/round1/runs.csv
python scripts/round1_summary.py results/round1/runs.csv results/round1/summary.csv
```

Each trace runs three times: no prefetching (`-b -N`), stride prefetching (`-b`) and a perfect data cache (`-b -d -N`). `headroom` is how much faster the perfect data cache is than no prefetching, and `stride_capture` is the share of that headroom the stride prefetcher already gets. The archived driver skipped files by name. See the campaign guide for measured worker sizing and validated resumption.

## Historical main experiment: B-Fetch with each lookahead predictor

The [blocked-load retry report](docs/retry/README.md) documents the optional `-K probe=N` extension, its verification, and the trace selection behind the status report's 4% and 23% oracle gains.

The core always uses perfect branch prediction, so only the predictor that drives B-Fetch's lookahead changes between runs. Every trace runs B-Fetch with the oracle, the tournament predictor, TAGE-SC-L (`cbp -B core`) and RUNLTS (`cbp_runlts -B core`), all with `-K brtc=4096,mht=2048,width=4`, plus RUNLTS without prefetching to measure its accuracy. The binaries are frozen in `bin/` so that source changes do not mix into a running batch.

```bash
python scripts/parse_logs.py results/main_v1 results/main_v1/runs.csv
python scripts/main_summary.py results/round1/runs.csv results/main_v1/runs.csv results/main_v1/summary.csv results/round1/candidates_headroom20.txt
python scripts/report_numbers.py results/main_v1/summary.csv
```

`v5` is the main run: the paper's per-load filter with no probes (`probe=0`, the default), started with `ORACLE_EXTRA=shadow=1` so the oracle runs also score TAGE-SC-L, plus `scripts/run_shadow_v5.sh` for RUNLTS. `v1` and `v2` let one blocked filter candidate in 16 or 64 through as a probe, which is not in the paper, and are kept only as a diagnostic. All runs reuse the RUNLTS-only runs of `v1`. The historical driver treated a leftover `.tmp` as a claim. The audit demonstrated missed jobs after interruption.

Results of `v5`, the main run, on all 105 traces: the paper's per-load filter stops 86% of B-Fetch's candidates on the median trace, so B-Fetch slows no trace by more than 1% but the oracle gains at least 5% on only 5 traces (fp_1, infra_1, infra_5, infra_7, int_21). On those, the tournament predictor keeps 38% of the oracle's gain on average, TAGE-SC-L 42% and RUNLTS 44%. Only 38% of B-Fetch's predicted addresses fall in the right block.

## Historical sensitivity: confidence threshold, table sizes and bandwidth

`scripts/run_sens.sh` reruns B-Fetch with the frozen v5 binaries, so the results compare directly with `main_v5`. No code change was needed: `-C`, `-K brtc=,mht=` and `-W` already exist in those binaries.

```bash
python scripts/sens_summary.py results/sens results/round1/runs.csv results/main_v5/runs.csv
```

| Sweep (`SETS`) | Values | Predictors |
|---|---|---|
| `conf` | `-C 0.5`, `0.6`, `0.9` (v5 uses 0.75) | tournament, TAGE-SC-L, RUNLTS; the oracle never loses confidence |
| `tables` | paper's `brtc=256,mht=128`, and `brtc=1024,mht=512` (v5 uses 4096 and 2048) | all four |
| `bw` | `-W 10` and `-W 20` cycles per LLC block (128 bytes by default, v5 is unlimited) | no prefetching, stride and all four |

By default it runs the 45 traces in `results/round1/candidates_headroom20.txt`, 1305 runs in total. `TRACES=all` runs all 105 traces, and `SETS="conf"` runs one sweep. The summary prints the v5 rows on the same traces as the reference point of each sweep.

On an Apple Silicon Mac, add `--platform linux/amd64` to `docker build` and `docker run`, because the frozen binaries are x86-64. They then run under emulation and take longer.

With 22 parallel jobs and 16 GB for Docker, 10 runs of `infra_8` were killed for lack of memory. Rerunning with 4 jobs finished them, so use fewer jobs if memory is short.

Results on the 45 traces, in `results/sens/summary.txt`. Gains are on the 5 focus traces, over no prefetching:

| Setting | Oracle | Tournament | TAGE-SC-L | RUNLTS |
|---|---|---|---|---|
| v5: `-C 0.75`, 4096/2048, unlimited | 11.3% | 5.6% | 5.9% | 6.2% |
| `-C 0.5` | - | 6.3% | 6.5% | 6.3% |
| `-C 0.9` | - | 3.6% | 5.0% | 5.9% |
| paper's tables, 256/128 | 8.5% | 5.6% | 5.5% | 5.3% |
| `-W 10` | 9.8% | 5.6% | 5.7% | 6.4% |
| `-W 20` | 8.8% | 7.6% | 4.9% | 5.7% |

Lowering the threshold to 0.5 deepens RUNLTS's lookahead from 7.6 to 11.6 branches but adds under 1 point for the real predictors. The paper's tables cut the oracle's lookahead from 19.9 to 8.7 branches and its gain from 11.3% to 8.5%, so the larger tables matter for the oracle but barely for the real predictors, which the threshold stops earlier anyway. Limiting bandwidth costs the oracle 1.5 to 2.5 points but barely changes the real predictors or stride (12.8% unlimited, 12.7% at `-W 10`, 12.4% at `-W 20` over all 45 traces), so these limits do not bind on these traces. No setting closes the gap to the oracle, so the per-load filter and address accuracy remain the main limits.

## Historical side tests on cache pollution

| Folder | Script | What varies |
|---|---|---|
| `results/mitig` | `scripts/run_mitig.sh` | LRU insertion of prefetches in L2 and L3, in all levels, filter start value |
| `results/filter` | `scripts/run_filter.sh` | probe period and filter threshold, oracle lookahead |
| `results/diag` | by hand with `bin/cbp_diag` | infra_2 with average demand latency per cache level |
| `results/shadow` | `scripts/run_shadow.sh`, `scripts/run_shadow2.sh` | TAGE-SC-L and RUNLTS scored on the same oracle-path branches by depth, and RUNLTS with true register values |

`python scripts/variant_summary.py results/round1/runs.csv v1=results/main_v1/bf_oracle p64=results/filter/p64` compares variants trace by trace.

Shadow results, v5: on the same branches, RUNLTS makes 14% fewer mispredictions than TAGE-SC-L on the first lookahead branch but only 5% fewer at depth 16 to 31, over all 105 traces. Giving RUNLTS the true register values along the path cut its mispredictions at that depth by 6% on 26 traces, but 93% of that came from fp_8, and without it the cut is 0.5%. Earlier versions of this file said that stale register values explain most of the drop, which these numbers do not support. [rbias_projection.md](docs/rbias_projection.md) repeats the test on the corrected simulator with all 105 traces. TAGE-SC-L's shadow scores are in `results/main_v5/bf_oracle`, RUNLTS's in `results/shadow_v5`. `python scripts/shadow_summary.py results/shadow results/round1/runs.csv results/main_v1/runs.csv [base new]` prints the table.

## Third-party code

- `cbp2025/` comes from github.com/ramisheikh/cbp2025 at commit 6074966. Its files keep their original BSD-style notices from NC State University and ARM.
- `cbp2025/lib/spdlog/` is the spdlog logging library with the bundled fmt library, both under the MIT license.
- `cbp2025/predictors/runlts/` is RUNLTS by Koizumi et al., the winning entry of the 2025 Championship Branch Prediction, taken from the public release on the CBP2025 workshop page. We added the read-only lookahead methods described in `docs/bfetch_design.md`. The release came without a license file. All credit for the predictor goes to its authors, and we will take the code down if they ask.
