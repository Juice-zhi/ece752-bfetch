# Why three traces hold most of the gain, and two checks on the baselines

Run on 2026-12-15. These are diagnostic runs. The three patches are not part of the simulator or of the
published study, and nothing in `results/` was changed.

## Reference

| Item | Value |
|---|---|
| Source | commit `79a2efcefaae3ccf4974ad566b308fde9e905a1b`, directory `cbp2025`, plus one patch from `patches/` per build |
| Reference binary | `bin/cbp_corrected`, SHA-256 `1cef5c351c589dc7f1b347a24836999b4bbd06046246906a242635f66f594da8` |
| `perfect_cache_store_hold.patch` build | SHA-256 `cb7662de2e1b5a0996dba3f4a3faafb4b522e533a9848e01b239f0aa7456e6f1` |
| `only_these_loads_and_distance.patch` build | SHA-256 `e386167de5f7a140551356a7dddecae5fbd9c4a9dc8e2e1e780cf9ca5b8b6a59` |
| `stride_reach.patch` build | SHA-256 `884438d0918601639851d8a8843fe33441dd04e07484b15efdd9f95210388995` |
| Toolchain | Docker image `cbp-dev:ssl`, `sha256:4dc905d1dbaa856a9e48f665b125c0945dee5d814771aaa7ee6ff546be956d14` |
| Build | unpack `cbp2025` from the commit into `src`, run `patch -p2` there, then `make -j8 cbp` |
| Settings | `--memory-disambiguation ideal_disjoint -b`, B-Fetch with `-K brtc=4096,mht=2048,width=4`, as in `scripts/run_corrected.sh` |
| Traces | the 105 CBP2025 training traces, hashes in `traces.sha256` |
| Seeds | none, the simulator is deterministic |
| Disabled check | with its switch off, each build reproduces the stored logs byte for byte: fp_12 without prefetching and with a perfect data cache, infra_8 with the oracle and with TAGE-SC-L, and stride on the three large traces. The stride build also reproduces web_21, int_22 and infra_2 at unlimited bandwidth and at one L3 block every 10 and 20 cycles |
| Logs | `logs/` |

Gain is IPC over the IPC without prefetching, minus one. Means are geometric over all 105 traces. Saved time is
the cycles a run saves against no prefetching, divided by the cycles that full B-Fetch saves.

## 1. The three traces follow linked lists with mostly even spacing

Simulator runs, logs in `logs/only_list/dist.*`. `DIAG_ONLY_PCS` lets B-Fetch prefetch only for the loads that read
the list nodes.

| Trace | Loads | Gain with the oracle | Full oracle gain | Saved time, oracle | Saved time, TAGE-SC-L |
|---|---|---:|---:|---:|---:|
| infra_8 | `4000006affe0` | 243.8% | 298.0% | 94.7% | 70.7% |
| infra_5 | `4000006affe0` | 128.6% | 155.8% | 92.4% | 72.1% |
| int_22 | `2a0cd4`, `2a0cf0` | 94.9% | 94.9% | 100.0% | 99.9% |

infra_8 and infra_5 run the same loop at the same address. Each node holds the address of the next one, so the
core cannot start on a node before the last one has arrived. Without prefetching infra_8 spends 110 cycles per
node, with TAGE-SC-L 43, with the oracle 28 and with a perfect data cache 9. One round of that loop has 14
branches, and TAGE-SC-L mispredicts about one of them. Real walks cover about 2 branches there and the oracle 27 to 32, which is where the oracle's extra gain on
these two traces comes from. A node of the int_22 list takes 2 branches, so real walks of 6 branches are enough.

Trace measurements with `scripts/trace_loads.cc`, output in `logs/trace_loads/`, for the part of each trace after the
first 10 million instructions. `loop_*.txt` shows the instructions of one round. The step from one address
of the load to the next is the same in 93% of the cases on infra_8, 71% on infra_5 and 100% on int_22. The
steps are -48, -48 and -32 bytes.

Negative result: the load that makes 97% of int_22's trips to main memory, `2a0d54`, gives no speed at all.

The loop in infra_8 looks like the C library routine that merges freed memory blocks. That is a reading of the
instructions. The traces have no function names.

### Other traces that wait as long

Waiting time is one minus the IPC without prefetching over the IPC with the perfect data cache of section 3. Eleven traces wait
for more than 60% of their time. The regularity column comes from an idealized window model,
`scripts/window_model.cc`, output in `logs/window_model/`, so it is an estimate. It is the share of steps equal to the load's most common step,
weighted by the cycles for which each load holds up the window. The model gives IPC 0.56, 0.71 and 2.27 for the
three large traces, against 0.56, 0.64 and 1.99 in the simulator.

| Trace | Waits | Regularity | Oracle gain | TAGE-SC-L gain | Oracle gain with retry |
|---|---:|---:|---:|---:|---:|
| infra_8 | 91% | 86% | 298.0% | 154.2% | 373.4% |
| infra_5 | 90% | 55% | 155.8% | 91.1% | 163.6% |
| int_22 | 60% | 88% | 94.9% | 89.9% | 99.6% |
| infra_7 | 61% | 80% | 15.7% | 8.9% | 31.4% |
| int_18 | 73% | 92% | 0.1% | 0.5% | 44.5% |
| infra_4 | 61% | 26% | 5.8% | 2.0% | 20.2% |
| int_23 | 68% | 21% | 0.2% | 0.1% | 1.1% |
| infra_15 | 80% | 5% | 0.0% | 0.0% | 1.0% |
| infra_10 | 69% | 4% | 0.2% | 0.2% | 2.3% |
| infra_14 | 68% | 4% | 0.3% | 0.3% | 2.4% |
| int_32 | 76% | 2% | 0.0% | 0.0% | -4.5% |

int_18 has the same kind of list, but the per-load filter drops 98% of its candidates. Letting 1 in 64 through
brings 44.5% with the oracle and 51.1% with TAGE-SC-L.

## 2. The stride prefetcher of the study looks only 2 strides ahead

`PREFETCH_MULTIPLIER` in `stride_prefetcher.h` is 2, the simulator's own value. On infra_8 and infra_5 the median
B-Fetch prefetch for the list lies 16 nodes past the newest register value. `DIAG_STRIDE_DISTANCE` changes the
reach of the stride prefetcher and nothing else.

| Prefetcher | Geomean, 105 traces | Without the three | Faster than 1% | Slower than 1% |
|---|---:|---:|---:|---:|
| Stride, 2 ahead, the study | 2.25% | 1.21% | 30 | 0 |
| Stride, 8 ahead | 4.67% | 2.51% | 56 | 0 |
| Stride, 16 ahead | 5.85% | 3.61% | 58 | 0 |
| Stride, 32 ahead | 6.72% | 4.33% | 61 | 0 |
| B-Fetch, TAGE-SC-L | 2.59% | 0.46% | 14 | 0 |
| B-Fetch, RUNLTS | 2.71% | 0.48% | 16 | 0 |
| B-Fetch, oracle | 3.69% | 0.81% | 18 | 0 |

Stride with a reach of 16 is ahead of TAGE-SC-L by 3.17%, 95% interval 1.81 to 5.14, and ahead of the oracle by
2.08%, interval 0.50 to 4.10. Intervals resample the 105 traces 10,000 times with seed 1. Of its L1 prefetches
88% are used, against 70% for TAGE-SC-L, and L3 misses including prefetches rise by 3.3%, against 11.7%. Against
the oracle a reach of 8 is ahead by 0.94%, interval -0.52 to 2.70, and a reach of 32 by 2.91%, interval 1.28 to 4.99.
The gain still grows at 32, so 16 is not the best case for stride.

With one 128-byte L3 block from main memory every 20 cycles, `-W 20`, against no prefetching at that bandwidth:

| Prefetcher | Geomean, 105 traces | Without the three | Faster than 1% | Slower than 1% |
|---|---:|---:|---:|---:|
| Stride, 2 ahead | 2.19% | 1.18% | 28 | 0 |
| Stride, 16 ahead | 5.66% | 3.49% | 56 | 0 |
| B-Fetch, TAGE-SC-L | 2.03% | -0.04% | 12 | 11 |
| B-Fetch, RUNLTS | 2.08% | -0.05% | 12 | 12 |
| B-Fetch, oracle | 2.49% | -0.25% | 12 | 30 |

There a reach of 16 is ahead of the oracle by 3.09%, interval 1.52 to 5.09, and of TAGE-SC-L by 3.56%, interval 2.23
to 5.47. The B-Fetch logs are those in `results/sens_corrected`.

Logs: `logs/stride_reach/all_d8`, `all_d16`, `all_d32` and `all_d16_W20`, 105 each, and the sweep on the three
traces. `stride_reach.sh`, `stride_reach_all.sh` and `stride_reach_more.sh` run the simulator, `stride_reaches.py` and
`stride_slow_memory.py` compute these tables and intervals from the logs.

| Trace | Stride 2 | 8 | 16 | 32 | 64 | TAGE-SC-L | Oracle |
|---|---:|---:|---:|---:|---:|---:|---:|
| infra_8 | 61% | 169% | 191% | 225% | 263% | 154% | 298% |
| infra_5 | 43% | 101% | 110% | 120% | 125% | 91% | 156% |
| int_22 | 31% | 77% | 71% | 71% | 70% | 90% | 95% |

So the statement that B-Fetch beats stride holds only against the simulator's default reach. The comparison
between branch predictors does not depend on the stride prefetcher.

## 3. A perfect data cache is never slower

The study reports 3.53% less IPC on fp_12 with a perfect data cache. The cause is in the simulator. With a real
cache a store stays in the store queue until its L1 write is done. With `-d` there is no such write, so the store
leaves the queue at once. Fewer loads then find their data in the queue, where it takes 1 cycle, and more read it
from the L1, where it takes 3. fp_12 almost never misses, so it only sees this loss. The patch keeps each store
in the queue for the L1 latency, as an ordinary hit does.

| Perfect data cache | Geomean, 105 traces | Without the three | Faster than 1% | Slower than 1% | fp_12 |
|---|---:|---:|---:|---:|---:|
| The study | 37.95% | 31.69% | 100 | 1 | -3.53% |
| With the patch | 38.73% | 32.45% | 104 | 0 | +2.16% |

On fp_12 the share of loads that find no older store goes from 59.18% back to 56.05%, the value without
prefetching.

## Not done

The RUNLTS binary was not rebuilt with the patches. Only `ideal_disjoint` was run, and slow memory only for the
stride prefetcher with a reach of 16. A run at one block every 10 cycles was started and dropped. The reach of 16 was
chosen after a sweep on the three large traces and before any run on all 105. Reaches of 8 and 32 came later. Reaches
of 64 and more were run only on the three. The report of 2026-12-15 uses
the repaired perfect data cache. `docs/corrected_study.md` and the slides still carry 37.95%.

The scripts keep the paths of the run. `/w` is the work directory, with one source tree per patch in `/w/fp12/src`,
`/w/only/src` and `/w/strided/src`, and `/traces` is the trace directory.
