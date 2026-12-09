# Presentation summary and matched local observations

The final static ELF ran both bundled traces under two memory policies. Each trace-policy pair has three p0/p64 lookahead pairs and two shared controls. Both independent executions of all 32 configurations produced identical raw stdout and stderr. The legacy missing-file repair preserved every metric, configuration, termination and window value of the preceding candidate across this matrix. The primary model suppresses core conditional redirect penalties while still predicting, training and scoring the linked TAGE core. These are full-trace validation runs from reset. [Raw native reports and receipts](evidence/release-bundled.json.gz) · [Preceding candidate](evidence/bundled-native.json.gz)

## Retry within each lookahead configuration

All cycle differences are p64 minus p0. The two rightmost columns count issued probes whose disposition is still outstanding at the final snapshot (including unperformed lookups and undelivered feedback) and the change in backing-memory read requests across all streams.

| Trace | Disambiguation | Lookahead | p0 cycles | p64 cycles | Δ cycles | p64 probes issued | p64 useful first touches | p64 timely data uses | p64 unresolved | Δ memory reads |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| INT | ideal_disjoint | tage-sc-l | 313,938 | 313,886 | -52 | 992 | 0 | 0 | 158 | +154 |
| INT | ideal_disjoint | tournament | 323,581 | 323,184 | -397 | 512 | 2 | 2 | 126 | +144 |
| INT | ideal_disjoint | oracle | 309,889 | 308,740 | -1,149 | 3,643 | 4 | 4 | 475 | +664 |
| INT | conservative | tage-sc-l | 581,621 | 581,638 | +17 | 456 | 1 | 1 | 62 | +41 |
| INT | conservative | tournament | 588,292 | 588,292 | +0 | 177 | 0 | 0 | 28 | +22 |
| INT | conservative | oracle | 580,223 | 579,976 | -247 | 3,823 | 2 | 2 | 454 | +451 |
| FP | ideal_disjoint | tage-sc-l | 157,074 | 157,074 | +0 | 109 | 0 | 0 | 18 | +12 |
| FP | ideal_disjoint | tournament | 157,074 | 157,074 | +0 | 111 | 0 | 0 | 25 | +20 |
| FP | ideal_disjoint | oracle | 156,924 | 156,924 | +0 | 239 | 0 | 0 | 49 | +35 |
| FP | conservative | tage-sc-l | 417,095 | 417,095 | +0 | 246 | 0 | 0 | 40 | +2 |
| FP | conservative | tournament | 417,095 | 417,095 | +0 | 139 | 0 | 0 | 16 | +7 |
| FP | conservative | oracle | 416,728 | 416,728 | +0 | 870 | 0 | 0 | 110 | +74 |

## Shared controls

| Trace | Disambiguation | No prefetch cycles | Stride cycles |
| --- | --- | ---: | ---: |
| INT | ideal_disjoint | 349,793 | 318,318 |
| INT | conservative | 617,812 | 559,509 |
| FP | ideal_disjoint | 157,074 | 153,837 |
| FP | conservative | 418,611 | 416,117 |

## Interpretation for the pilot

* **Disambiguation changes the baseline.** The largest absolute shifts persist in no-prefetch controls. Conservative issue waits for unknown stores; the ideal comparator bypasses byte-disjoint ones. The INT perfect-core oracle p0/p64 values recover the diagnostic sensitivity in both modes. Agreement follows from a specified policy and verified issue/forwarding events. [Byte-level witnesses and matched interventions](memory-disambiguation.md)
* **A first touch cannot assign the paired cycle effect.** Under ideal disambiguation, INT TAGE p64 finishes 52 cycles earlier with zero useful L1 probes and 154 extra memory reads. Ordinary and retry issues, lower-level residency and demand timing can all change. Under conservative disambiguation it finishes 17 cycles later despite a timely probe use. Further per-address interventions would be needed to attribute either difference to a particular transaction. [Ownership model](../simulator/cache.md) · [Recount](measurement.md)
* **On FP, all six p0/p64 pairs tie in cycles.** Every enabled arm still sends probes and increases total memory reads. The no-prefetch and stride controls expose independent effects of register cracking and memory policy. The real-core historical diagnostic uses different penalty settings and has its own matched controls. [Historical builds](historical-comparison.md)
* **Correctness and hardware cost have different evidence.** Multi-cycle history and RNG isolation, ordered retirement and ownership conservation were tested in executable counterexamples. Port counts, unbounded miss buffers and global-phase fairness are analytical model properties. Population claims require preregistered campus runs; the missing RUNLTS adapter is a separate research objective. [Verification matrix](verification-matrix.md) · [Pilot gates](pilot.md)
