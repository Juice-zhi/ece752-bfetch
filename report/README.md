# Final report

`main.tex` and `refs.bib` are the source of the four-page course report, "Revisiting B-Fetch with Modern Branch Predictors". `main.pdf` is the build of 2026-12-15. The team edits the copy in the Overleaf project CS752, so compare the two before you change this one.

## Check the numbers

```bash
python report/check_numbers.py report/main.tex .
```

The script runs no simulation. It reads the raw logs under `results/` and under `report/diagnostics/logs/`, computes the numbers that the report states about our runs and looks for the sentence or table cell that holds each one. A wrong number, or a sentence that was reworded without updating the script, shows up as MISSING. On 2026-12-15 all 148 checks passed with Python 3.12.7 on the logs of commit 38e5a2d and the diagnostics of 2026-12-15. An older checkout lacks the sensitivity and register-value logs.

| Part of the report | Raw logs, under `results/` unless the path says otherwise | Commands, configuration and toolchain |
|---|---|---|
| Table I to Table III, Fig. 2, Fig. 3 | `corrected/ideal_disjoint` | [corrected_study.md](../docs/corrected_study.md) |
| Stride with a reach of 8, 16 and 32, also with slow memory, perfect data cache, Section IV-B | `report/diagnostics/logs` | [diagnostics](diagnostics/README.md) |
| Loads that wait for older stores | `corrected/conservative` | [corrected_study.md](../docs/corrected_study.md) |
| Table IV | `rbias` | [rbias_projection.md](../docs/rbias_projection.md) |
| Table V, hollow markers in Fig. 3 | `sens_corrected`, `corrected/ideal_disjoint` | [sensitivity_corrected.md](../docs/sensitivity_corrected.md) |
| Results on the original simulator | `round1`, `main_v5`, `shadow_v5` | [README.md](../README.md), [history.md](../docs/retry/history.md) |

## How to read the numbers

- **Gain.** Geometric mean over traces of the IPC ratio to the same core and memory without prefetching, minus one. Every trace has equal weight.
- **Traces.** All 105 training traces of CBP2025. The nine focus traces are those where B-Fetch with the oracle gains at least 5% in the main runs.
- **Seeds.** The simulator takes no seed. Intervals resample the traces 10,000 times with seed 1. Another seed or trace order moves their ends by a few hundredths of a point.
- **Estimates.** The curves and the 98.4% in Fig. 3 and the 105 KB of the larger tables are analytical. The statement that the loads that matter on six other slow traces rarely follow a fixed step comes from an idealized window model. All other numbers about our runs are trace measurements.
- **Share of the gain.** The three traces hold 78% of the oracle's gain and 82% to 83% of the gain of the real predictors, as a share of the summed logarithms of the IPC ratios. The report says about 80%.
- **Time saved.** Cycles without prefetching minus cycles with prefetching. For the list nodes it is divided by the cycles that full B-Fetch saves with the same predictor.
- **Perfect data cache.** The report uses the repaired runs. `docs/corrected_study.md` still lists 37.95%, the value before the repair.
- **Our calculation from the B-Fetch paper.** The speedup of 1.23 at every predictor size divides the values in its Figure 13 by the baselines in the same figure.
- **Not checked by the script.** The size of the tournament predictor, 6.1 KB, and the values quoted from other papers.
- **Rounding.** The projected setting in Table IV has 78.948 at depth 16 to 31. The report prints 78.9. The note in `docs/rbias_projection.md` prints 79.0 because it rounds 78.95 again.
