# Supplemental observations from frozen RUNLTS v5

These records were recovered from the pre-checkpoint sample checks. The source archive SHA-256 is `6bf6cfc03eea1d6e3b8c41bb8c22a106823dd2fce5e06ebe8b354e0f308ab7b3`. The checkpoint is `131fb6204a4ab1305c928ee29dc9df294fe3e66d`.

## Integer sample with stride enabled

[int-stride-on.log](int-stride-on.log) contains the original aggregate simulator output for archive member `simulations/onboarding/bfetch/runlts/int/sample_int_trace.log` (SHA-256 `d162bf06bd65bd25fa26a208400ba238ea711276a7e785b8ebe4847f03cc9c03`). The frozen RUNLTS v5 simulator used perfect core branch prediction, core lookahead, the stride prefetcher enabled, and retry disabled. It recorded 997,301 instructions, 307,528 cycles, 270 conditional mispredictions, 97,329 lookaheads and 65,685 B-Fetch issues. The checkpoint's RUNLTS matrix disabled stride. This single observation from a predictor with documented repeatability issues does not establish the performance effect of retry or stride.

## Numbered floating-point repeats

The six numbered FP outputs in archive directory `simulations/tmp.ONfLuSjMPQ/` used core lookahead with stride and retry disabled. Each output is byte-identical to a stdout record in the checkpoint's [frozen-runlts.jsonl.gz](../frozen-runlts.jsonl.gz). Select the record with `case = ["fp", "core", 0, 0]` and the indicated repeat number. The table preserves the observed run order without duplicating the logs.

| Archived file | Matching checkpoint repeat | Conditional mispredictions |
|---|---:|---:|
| on-1.log | 1 | 1106 |
| on-2.log | 1 | 1106 |
| on-3.log | 2 | 1080 |
| on-4.log | 1 | 1106 |
| on-5.log | 2 | 1080 |
| on-6.log | 1 | 1106 |

All six runs took 156,580 simulated cycles. The separate ten-launch diagnostic is summarized in the [development guide](../../../docs/development.md). The numbered archive files establish the sequence of these six launches only.
