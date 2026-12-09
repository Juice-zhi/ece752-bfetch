# When does a filter decision see the feedback?

The L1 code queues an owner, sign and probe flag at an access. The production event has no timestamp. The host drains it in the instruction step even when the cache access used a later modeled cycle (cbp2025/lib/cache.cc lines 115–124, 149–164 and uarchsim.cc lines 607, 650–660, 690, 825). The walk computes future candidate times inside that same host traversal (bfetch.h lines 705–725). Ordering comparisons below use the L1 **access** timestamp. This gives hardware the benefit of zero time for tag comparison and feedback transport.

## Independent replay and sensitivity

The observer records every candidate's modeled generation time, representative PC and actual allow bit, and every delivered update's L1 access time, host fetch time, owner, sign and probe bit. Starting with all 6,144 counters at two, replay the three actual hash functions and saturate each bank separately. The script requires exact host-order agreement on every queried decision. It then asks two distinct questions.

1. With the event stream up to this decision held fixed, what happens if we exclude updates whose access is still in the future? Keep the order of all other already-delivered updates. A flip proves that access-time information affected the actual gate. This test includes shared banks and intervening saturating updates.
2. What would this frozen list of candidates see if **all** observed callbacks and queries were stably sorted by their modeled times? This can include callbacks that the host learned after a query. It still fixes the observed PC and outcome stream, so it cannot predict a counterfactual IPC.

A separate live sensitivity test places delivered events in a stable timestamp-ordered queue. At each stock drain hook, only events whose access cycle has arrived by the current fetch cycle may train. This changes the later candidate and outcome stream. It can postpone feedback beyond a candidate's modeled generation time, retains batched lookahead and the original out-of-order cache tag handling, and can leave pending callbacks at EOF. Interpret it as a timing perturbation. We also ran a candidate-time fence on an independently generated loop. [Independent single-owner witness](../simulation/timing.json)

On the bundled integer trace, the stock core-predictor p64/p0 pair took 315,316/315,435 cycles. The delayed pair took 315,682/315,435 cycles. The oracle p64/p0 pair moved from 308,240/309,105 to 308,850/309,105. At N=64, deleting host-prefix future updates flipped 9 core and 26 oracle gates; at N=0 it flipped 10 and 14. The control can end at identical p0 cycles despite individual gate differences. The first oracle N=64 witness is a positive probe whose cache use was five cycles in the future. We independently reproduced these gate counts through a separate cache-observer build before replaying the final combined patch. The raw simulator reports are compressed. The replay summaries include a digest of the normalized decisions/feedback stream (PC and sign included), event counts, first differing decision and both flip directions. The observer-only control must equal the corresponding complete historical revised stdout before replay. The original full event streams can be regenerated locally. [Observation and sensitivity patch](defer.patch) · [Replay implementation](replay.py) · [Results](replay.json) · [Live sensitivity reports](sensitivity.json.gz) · [Comparison](sensitivity.txt)

```bash
set -euo pipefail
scratch=$(mktemp -d)
git archive 2e66acc75fe64261ed25cd164c0432658b31a84f cbp2025 | tar xf - -C "$scratch"
patch -d "$scratch" -p1 < audit/timing/defer.patch
make -C "$scratch/cbp2025" -j2 cbp
python3 audit/timing/sensitivity.py "$scratch/cbp2025/cbp" "$scratch/results"
```

## The pipeline drops a dependency when operand A is the zero register

For B and C readiness checks, both the normal execution path (uarchsim.cc lines 553–567) and the value-prediction helper (lines 201–212) test operand A against RFZERO. A three-source instruction can thus ignore both real dependencies. In a 32-instruction synthetic chain of four-cycle ALU operations, moving the sole R1 dependency from A to B, with architectural zero in A, cut the modeled time from **138 to 15 cycles**. Moving it to C also gave 15. Both the baseline and revised clean builds reproduced this. A scratch change checking each source's own ID restored 138 for all three encodings. The experiment uses a branch-free trace and disables I-cache lookup, isolating core readiness from B-Fetch. Its impact on a particular training trace requires measurement. [Trace generator and entry-point test](dependencies.py) · [Source change](operands.patch) · [Output](dependencies.txt)

```bash
set -euo pipefail
scratch=$(mktemp -d)
git archive 2e66acc cbp2025 | tar xf - -C "$scratch"
patch -d "$scratch" -p1 < audit/timing/operands.patch
make -C "$scratch/cbp2025" -j2 cbp
python3 audit/timing/dependencies.py ./cbp2025/cbp "$scratch/cbp2025/cbp"
```
