# RUNLTS's RBias with projected register values

RUNLTS's RBias component predicts a branch from the values of the registers it trusts for that branch. When RUNLTS drives B-Fetch's lookahead, RBias keeps the register values that were ready when the walk started, and they go stale as the walk moves ahead. The status report listed a best-effort item for this: project register values along the predicted path for RBias. It expected up to 6% fewer deep lookahead mispredictions, because the true values had given that on 26 traces of the historical simulator.

This note connects RBias to the register projector that pull request 2 added to `main` and measures it on the corrected simulator with all 105 traces. Depth is the number of branches a walk crossed before the scored branch, so depth 0 is the branch that starts the walk. Points 1 to 5 count mispredictions along the oracle's path, where every setting predicts the same branches.

1. **Projecting every register does not help.** RUNLTS makes 0.9% more mispredictions at depth 1 to 31.
2. **Dropping stale values makes RUNLTS a little more accurate.** If RBias ignores every register the path may have changed, mispredictions fall by 1.4% at depth 1 to 31 and by 2.9% at depth 16 to 31. At that depth 44 traces improve by at least 1% and 1 gets worse.
3. **Projections add almost nothing to that.** Projecting only where the core usually has a value for the register gives 1.6% fewer mispredictions instead of 1.4%, and it needs the projector and a 16 KB table.
4. **True values give no gain overall.** They make 1.3% more mispredictions at depth 1 to 31, with 17 traces at least 1% better and 62 worse. So a better projector alone would not help. RBias learns from the values the core has when it predicts, and those are rarely fresh.
5. **The 6% came from one trace.** fp_8 holds 93% of that gain. On the other 25 traces the true values cut deep mispredictions by only 0.5%.
6. **B-Fetch does not get faster.** When RUNLTS drives the walks, every setting comes out slightly slower than the start values, from 0.03% on geomean with projected or true values to 0.12% with the cleared setting. Most of the 0.12% comes from infra_5, which loses 7.4%.

## The change

A walk may change a register in two ways. A block the walk crossed is known to write it, or an instruction in flight at the start writes it and RUNLTS does not have its value yet. `-K projected_rbias` decides what RBias sees for such a register from depth 1 on. At depth 0, and for every other register, RBias sees the start values. The option is off by default, and none of its settings is part of the B-Fetch paper.

| Name in this note | What a register the walk may have changed becomes | How to run it |
|---|---|---|
| Start values | It keeps its start value, as in the corrected study | default |
| Projected | The value projected for this branch, or unavailable without one | `projected_rbias=1` |
| Cleared | Unavailable | `projected_rbias=2` |
| Selective | The projected value where the core mostly had a value for the register at this branch, otherwise unavailable | variant `seen` in `results/rbias/pilot` |
| True values | The value in the trace, for registers the path writes | `shadow=2` |

RBias skips an unavailable register, as it does in the core while the instruction that writes the register has not executed. So the cleared setting lets RBias use only the registers that the path has left alone.

The projector takes the last value the machine knows and adds the change each block in between was learned to make. RBias also skips a register whose weight for the branch is negative, so the walk asks the projector only about registers with a weight of zero or more. Asking about all of them gave the same predictions on 12 traces.

The selective variant follows how RBias learns. RBias trains only on registers that have a value when the core predicts the branch. For each branch and register, a 2-bit counter goes up when the core predicts that branch with a value for the register and down when it has none. The walk takes a projection only where the counter is at least 2. The table has 1024 entries of 65 counters, picked by the branch address without a tag.

| Input to a decision | Where it comes from | When the machine has it |
|---|---|---|
| Registers a crossed block writes, and by how much it changes them | The projector's delta table | Learned when earlier instances of that block committed |
| Registers with a write in flight | Decoded instructions that have not retired | At decode |
| Value a projection starts from | The youngest write of the register that has completed, or the committed value | The write has completed by the cycle of the walk step |
| Registers RBias trusts at the branch | RUNLTS's own weights | Learned when earlier branches resolved |
| Whether the core mostly had a value, selective variant only | The 2-bit counters | Counted at the core's own earlier predictions |

When RUNLTS drives the walk, no future trace record reaches a prediction. The scored runs follow the oracle's path, so the branches and the outcomes in the lookahead history come from the trace there, for every predictor alike. The register values come from the trace only in the runs with true values, which serve as a diagnostic.

**Cost.** The projector has no size limit on its delta table and its branch target table, and reading it takes no time. Both favor the projection. RBias asks it for 5.9 registers per conditional branch from depth 1 on. The cleared setting needs no values, only the registers each block writes. One bit for each of the 65 registers RUNLTS tracks takes 32.5 KB for the 4096 blocks in our BrTC, while the paper gives all of B-Fetch 12.84 KB. The counters of the selective variant take 16 KB on top of the projector. `cbp` rejects the option, because TAGE-SC-L does not read register values.

## Setup

| Item | Value |
|---|---|
| Source | `main` at `20d15dc0b6be951deca59103f9700d25b9c79be2` plus commit `4b95b3f215dbe020a39052c24ea3ea0485035a66`, which adds the projected setting. The next commit adds the cleared one |
| RUNLTS binary | `bin/cbp_runlts_rbias`, SHA-256 `afaa8ea228786794432c4f7139add476276afe2c508a46337bb3e24903990a82` |
| TAGE-SC-L binary | `bin/cbp_rbias`, SHA-256 `6bcc939dda76e815a397262a8c408e8cadfdf0bea35088775a7ef2e5547b54bb` |
| Variant binary | `results/rbias/pilot/variants.patch` on that commit, SHA-256 `b2399e7b54589a8aa778e1f51cbac84a3a3841861c22eb8870580ba5aaae4115`. Its variants `clear` and `drive-clear` are the cleared runs, and `seen` and `drive-seen` the selective ones |
| Earlier variant binary | SHA-256 `d6f8316a78e171e7b922a37159da2f78ceb2de6a682a3c448677e5ba1470554d`, the same patch without `clear`. It made the logs of `path`, `loaded`, `seen-true`, `core_view`, `drive-true` and the 12 pilot traces of `seen` |
| Toolchain | Debian 12.15, g++ 12.2.0-14+deb12u1, libssl-dev 3.0.22-1~deb12u2, zlib1g-dev 1.2.13 |
| Commands | `TRACES=/proj/traces bash scripts/run_rbias.sh 28` and `results/rbias/pilot/run.sh` in the Docker image, then `python3 scripts/rbias_summary.py` |
| Core and B-Fetch | As in the [corrected study](corrected_study.md#setup): perfect branch prediction with `-b`, stride prefetching off with `-N`, `ideal_disjoint` memory disambiguation, `-K brtc=4096,mht=2048,width=4`, confidence threshold 0.75, depth limit 32 |
| Baselines | `nopf`, `bf_oracle` and `bf_runlts` of the corrected study, in `results/corrected/ideal_disjoint` |
| Cohort | The 105 CBP2025 training traces, with their SHA-256 in `results/rbias/traces.sha256`. The focus set is the 9 traces of the corrected study, where the oracle gains at least 5% |
| Metric | The change in mispredictions is pooled: the sum over all traces with a setting against the sum with start values, on the same branches |
| Randomness | RUNLTS starts from a fixed seed, and repeated runs of one binary agree. Intervals resample traces with seed 1, 2,000 times for mispredictions and 10,000 times for speed |
| Logs | `results/rbias/<configuration>/<category>/<trace>.log`, summarized in `results/rbias/summary.txt` |

The binaries are not in git.

## Results

### Accuracy on the same branches

The oracle drives these walks, so every setting is scored on the same branches. Timing and prefetches stay those of `bf_oracle`.

| Mispredictions per 1000 | depth 0 | 1 | 2 | 3 | 4 to 7 | 8 to 15 | 16 to 31 | 1 to 31 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| TAGE-SC-L | 83.2 | 105.4 | 99.6 | 95.9 | 91.7 | 86.2 | 84.6 | 88.4 |
| RUNLTS, start values | 69.8 | 83.0 | 80.4 | 78.4 | 78.5 | 79.0 | 79.7 | 79.5 |
| RUNLTS, projected | 69.8 | 85.9 | 83.4 | 82.0 | 80.9 | 79.8 | 79.0 | 80.2 |
| RUNLTS, cleared | 69.8 | 83.3 | 81.0 | 79.0 | 78.8 | 78.2 | 77.4 | 78.4 |
| RUNLTS, selective | 69.8 | 83.2 | 81.1 | 79.6 | 78.9 | 78.0 | 77.0 | 78.2 |
| RUNLTS, true values | 69.8 | 82.3 | 81.2 | 80.2 | 80.5 | 81.4 | 79.7 | 80.5 |

| Change against start values | Projected | Cleared | Selective | True values |
|---|---:|---:|---:|---:|
| Depth 1 | +3.5% | +0.4% | +0.3% | -0.8% |
| Depth 2 | +3.7% | +0.8% | +0.9% | +1.0% |
| Depth 3 | +4.6% | +0.7% | +1.5% | +2.3% |
| Depth 4 to 7 | +3.1% | +0.5% | +0.6% | +2.6% |
| Depth 8 to 15 | +1.0% | -1.0% | -1.2% | +3.1% |
| Depth 16 to 31 | -0.9% | -2.9% | -3.4% | +0.0% |
| Depth 1 to 31 | +0.9% | -1.4% | -1.6% | +1.3% |
| 95% interval at depth 1 to 31 | -0.6 to +2.4 | -2.0 to -0.8 | -2.6 to -0.9 | -1.9 to +4.8 |
| Median trace at depth 1 to 31 | +0.4% | -0.2% | -0.4% | +1.6% |
| Traces better and worse by 1%, depth 1 to 31 | 15, 38 | 33, 4 | 38, 5 | 17, 62 |
| 95% interval at depth 16 to 31 | -3.0 to +1.3 | -4.2 to -1.8 | -5.2 to -2.1 | -4.4 to +5.4 |
| Median trace at depth 16 to 31 | -0.4% | -0.7% | -1.2% | +1.1% |
| Traces better and worse by 1%, depth 16 to 31 | 35, 27 | 44, 1 | 58, 4 | 26, 55 |
| Traces outside the pilot, depth 1 to 31 | +1.1% | -1.4% | -1.6% | +2.9% |
| Traces outside the pilot, depth 16 to 31 | -0.8% | -2.8% | -3.3% | +2.3% |

With start values, RUNLTS makes 16.1% fewer mispredictions than TAGE-SC-L at depth 0 and 5.8% fewer at depth 16 to 31. Dropping stale values brings the second number to 8.5%, and the selective variant to 9.0%. True values leave it at 5.8%.

The cleared setting is also the safest. Its worst trace at depth 1 to 31 is infra_13 with 2.0% more mispredictions, against 24.0% on infra_5 for the projected setting and 19.5% on media_2 for the selective variant.

The selective variant makes 0.3% fewer mispredictions than the cleared setting at depth 1 to 31, with a 95% interval from 0.7% fewer to 0.1% more. At depth 16 to 31 it makes 0.6% fewer, with an interval from 1.1% to 0.1% fewer. Without int_12 the two numbers are 0.1% and 0.4%.

### Where the 6% came from

`results/shadow_v5` scored RUNLTS with start values and with true values on 26 traces of the historical simulator. One of them, fp_8, has 9% of their mispredictions at depth 16 to 31 and 93% of the gain.

| Change with true values at depth 16 to 31 | All traces | Without fp_8 |
|---|---:|---:|
| Historical simulator, 26 traces | -6.4% | -0.5% |
| Corrected simulator, the same 26 traces | -3.9% | -1.3% |
| Corrected simulator, all 105 traces | 0.0% | +1.1% |

The status report and earlier versions of the README read the pooled number as a sign that stale register values cause most of the drop in RUNLTS's edge over TAGE-SC-L at depth. That reading does not hold. On the historical runs without fp_8, RUNLTS makes 12.4% fewer mispredictions than TAGE-SC-L at depth 0 and 4.9% fewer at depth 16 to 31. With true values the second number is 5.4%, so they recover 0.5 of the 7.5 points. We have not found what causes the rest.

### What the projector covers

At every branch on the oracle's path, the run counts the registers the crossed block wrote, whether the projector has a value for them, and whether that value is right. A write counts as loaded if a load in the same block decides its value.

| Registers the crossed block wrote | Share | Projected | Right |
|---|---:|---:|---:|
| At every branch, computed | 40.7% | 40.8% | 33.3% |
| At every branch, loaded | 59.3% | 21.1% | 14.9% |
| Where RBias trusts the register, computed | 43.4% | 34.9% | 29.0% |
| Where RBias trusts the register, loaded | 56.6% | 17.6% | 11.3% |

Right means that all 64 bits match. RBias reads only a 12-bit digest, so it can see a few more values as right, at most those projected.

The projector has a value for 29% of all written registers, and 77% of those are right. It does worst on loaded values. The delta table can only learn values that stay the same or change by a fixed step, and loaded values often do neither.

With the projected setting, 18% of the registers RBias asks for come back with the last known value, 21% with a projection and 61% without a value. With the selective variant, 93% become unavailable. So it mostly drops stale values as well, and adds a projection in a few cases.

### Speed when RUNLTS drives the lookahead

| What RBias sees | Speedup over no prefetching | Against start values | 95% interval | Traces more than 1% faster, slower | Lookahead accuracy | Mean depth |
|---|---:|---:|---:|---:|---:|---:|
| Start values, `bf_runlts` | +2.71% | - | - | - | 93.10% | 3.89 |
| Projected, `runlts_rbias` | +2.67% | -0.03% | -0.06 to -0.01 | 0, 1 | 92.87% | 3.90 |
| Cleared, `pilot/drive-clear` | +2.58% | -0.12% | -0.30 to -0.01 | 0, 4 | 93.05% | 3.88 |
| Selective, `pilot/drive-seen` | +2.60% | -0.10% | -0.25 to 0.00 | 0, 3 | 93.04% | 3.88 |
| True values, `pilot/drive-true` | +2.67% | -0.03% | -0.07 to -0.01 | 0, 1 | 92.98% | 3.87 |
| Start values and projected addresses, `runlts_addr` | +2.88% | +0.17% | -0.28 to +0.71 | 5, 3 | 93.10% | 3.88 |
| Projected values and addresses, `runlts_both` | +2.78% | +0.07% | -0.11 to +0.31 | 3, 3 | 92.85% | 3.88 |

The first five rows use B-Fetch's own addresses and differ only in what RBias sees. No setting beats the start values there, in speed or in the mean accuracy of RUNLTS's own walks. The losses sit in a few traces. With the cleared setting infra_5 is 7.4% slower, infra_8 1.7%, infra_3 and infra_7 1.3%, and no other trace changes by more than 1%. No setting makes a trace more than 1% slower than no prefetching.

Projecting B-Fetch's addresses, which pull request 2 added, gives 0.17% on geomean, and projecting both gives 0.07%. Both intervals include zero, and infra_5 and infra_8 swing widely. With projected addresses infra_8 gains 24.9% and infra_5 loses 11.9%. With both projections infra_8 loses 4.0% and infra_5 gains 10.5%.

On these two traces a more accurate lookahead does not mean more speed. Seven configurations use B-Fetch's own addresses: the tournament predictor, TAGE-SC-L, and RUNLTS with the five kinds of register values. On both traces their IPC ranks exactly as the number of prefetches they issue. The rank correlation of IPC with lookahead accuracy is 0.64 on infra_5 and -0.14 on infra_8. The per-load filter stops about three quarters of the candidates there, so the prefetches that survive it seem to matter more than the accuracy of the path. We noticed this after seeing the results and have not tested it further.

### What limits the gain

1. **RBias does not learn to use fresh values.** It trains on the values the core has when it predicts. We counted them on 12 traces, for the registers RBias trusts at the branch.

   | Branches since the register was written | 0 | 1 | 2 | 3 | 4 to 7 | 8 to 15 | 16 to 31 | 32 to 63 | 64 or more |
   |---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
   | The core has the current value | 1.2% | 2.4% | 2.5% | 3.7% | 5.3% | 12.2% | 41.7% | 62.2% | 15.7% |

   If the register was written at most 15 branches earlier, the core has its current value in 5.1% of these cases, an older value in 3.0% and no value in 91.9%. A register that a crossed block writes was written at most 31 branches before the scored branch. So RBias has rarely trained on its fresh value, and true values make 62 of the 105 traces at least 1% worse.
2. **Better values would add little.** On the 12 pilot traces the selective variant cuts mispredictions by 1.7%. With true values in place of its projections it cuts them by 1.8%.
3. **RUNLTS's walks are short.** They cover 3.9 branches on average, and 8% of their checked predictions are at depth 16 to 31, against 42% when the oracle drives. So the depths where dropping stale values helps are rare in a real walk.

To gain more, RBias would need weights trained for the walk, for example a second copy that trains on projected values. We have not tried this.

### How the settings were chosen

We built the projected setting first, as the plain reading of the item, and the study's source has only that one. Then we compared variants on 12 pilot traces picked by hand: 8 of the 9 focus traces, plus fp_8, int_15, web_14 and compress_0 from the historical runs with true values.

| Change against start values, 12 traces | depth 1 | 2 | 3 | 4 to 7 | 8 to 15 | 16 to 31 | 1 to 31 | Better, worse by 1% |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| projected | +5.3 | +1.8 | +2.5 | +1.7 | -0.4 | -1.3 | -0.1 | 4, 6 |
| projected, in-flight registers left out | +1.0 | +0.4 | +1.4 | +2.4 | +1.7 | +0.3 | +1.0 | 4, 5 |
| cleared | +1.6 | +1.2 | +2.5 | +1.6 | -0.3 | -3.1 | -1.1 | 5, 0 |
| selective | +2.4 | +1.3 | +2.7 | +1.7 | -1.2 | -3.8 | -1.7 | 6, 0 |
| selective, with true values | +1.4 | +1.1 | +2.4 | +1.5 | -0.9 | -4.2 | -1.8 | 4, 1 |
| true values | -2.2 | -1.3 | -0.9 | -0.5 | -5.5 | -10.3 | -6.6 | 7, 4 |
| true values that loads decide | -1.1 | -3.1 | -1.9 | -2.8 | -7.2 | -11.6 | -8.1 | 7, 4 |

Among the variants that hardware could build, the selective one was the best on these traces and the cleared one came second. So we ran both on all 105 traces. The other 93 traces played no part in that choice, and they confirm that dropping stale values helps. With the cleared setting their mispredictions fall by 1.4% at depth 1 to 31 and by 2.8% at depth 16 to 31, and 28 of them improve by at least 1% at depth 1 to 31 against 4 that get worse.

We chose between the two after seeing all 105 traces. The selective variant is slightly better, but the source has the cleared setting, because it needs neither projected values nor a counter table.

The counters' table size and threshold were set once and not tuned. Smaller trials on 3 to 12 of the pilot traces found no other realizable rule that is clearly better, and they are not kept. They delayed each value by some branches, as the core's pipeline does, or treated integer, floating-point and flag registers separately.

fp_8 weighs heavily in this table too. On the other 11 traces true values cut mispredictions by 2.0%, the same as the selective variant, and the cleared setting by 1.4%.

## Checks

- **The option is off by default and then changes nothing.** On both samples, with both disambiguation policies, both builds print the same logs as the corrected study's binaries in 88 of 88 runs. On web_21, fp_1, int_21 and infra_4 they reproduce 48 of 48 stored logs of that study. Only the new line that reports `projected_reg` is ignored, in the runs that use it.
- **The cleared setting in the source is the one we measured.** We added it after the study, so we compared the current builds with the study's binaries and with the variant binary. On both samples all 80 pairs of runs agree. On full traces all 41 pairs agree too. 25 of them compare the cleared setting with the variant binary's logs, and 16 compare the default and projected settings with stored logs on web_21, fp_1, int_21 and infra_4. Only the lines that name the setting are ignored. The current `cbp_runlts` has SHA-256 `5c0dd3d93a101943cd1e8f69995efeee60c8706637d4c0795f221c1d9e5a51a5`, and `cbp` has `8d8bb1d315d7d02c7f54585572aa09ddce9f7e21548836920e553a5b7bf62132`.
- **The binaries can be rebuilt.** A clean export of commit `4b95b3f215dbe020a39052c24ea3ea0485035a66` builds both study binaries byte for byte, and the variant binary once the patch is applied.
- **Scoring does not disturb the machine.** All scored runs have the IPC of `bf_oracle`, on 105 of 105 traces for each setting. Runs that count the core's view have the IPC of `bf_runlts` on 12 of 12 traces.
- **The unit test drives the projector and the real RUNLTS through nested loops.** [projected_rbias.cc](../remediation/integration/tests/projected_rbias.cc) checks which registers get which value at each depth, for finished and in-flight writers, and that the cleared setting drops exactly the registers the path may have changed. It passes in a plain build and under ASan and UBSan, with leak detection off because RUNLTS never frees its history buffers. It catches 14 of 14 faults that we planted, 7 in the projection and 7 in the cleared rule.
- **The regression suite passes.** `results/rbias/regress/run.sh` runs `remediation/simulator/regress.sh` step by step in the Docker image, plus the predictor and projector tests of `remediation/integration`. All 28 steps pass on the final source, with the log in `results/rbias/regress/run.log`. The image has no git, so a shim answers the suite's git queries. The test programs are built with `-no-pie`, because GCC 12's ASan can hang under WSL2 otherwise.
- **The variant patch is isolated.** Without a variant it prints the logs of the study's binary in five modes on both samples. Its two builds print the same logs in the variants they share.
- **Invalid combinations stop with an error.** The option is rejected without a core-driven or scored walk, together with `shadow=2`, and by `cbp`.

## Not done and open questions

1. **The tables are idealized.** The projector's tables have no size limit, and a read costs no time and no port. The cleared setting takes the registers a block writes from the same tables. A real version would do worse.
2. **RBias is not trained for the walk.** Every setting uses the weights the core trains. We have not tried weights trained on projected values.
3. **The selective variant is not tuned.** It might gain more than the cleared setting with another table or threshold.
4. **One policy only.** Everything ran with `ideal_disjoint` memory disambiguation. We have not repeated it under `conservative`.
5. **True values leave out some registers.** `shadow=2` sets the registers the path writes. A register with a write in flight at the start stays unavailable until the path writes it.
6. **A few traces move the pooled numbers.** int_12 alone gives 0.2 of the 1.4 points of the cleared setting. The median trace improves by 0.2% at depth 1 to 31 and by 0.7% at depth 16 to 31.
7. **The slowdown on infra_5 is unexplained.** With the cleared setting RUNLTS issues 11% fewer prefetches there at almost the same lookahead accuracy. We have not traced why.
8. **RUNLTS's drop at depth is unexplained.** Its edge over TAGE-SC-L falls from 16.1% at depth 0 to 5.8% at depth 16 to 31. Dropping stale values recovers 2.7 of these 10.3 points.
