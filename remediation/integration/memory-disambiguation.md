# Memory disambiguation and forwarding

The primary continuity model uses `memory_disambiguation=ideal_disjoint`. CBP2025 explicitly assumes oracle memory disambiguation. Letting an independent load issue before a delayed store exposes the parallelism intended by that assumption. The choice precedes the production pilot. The `conservative` sensitivity asks how much the same machine depends on that ideal independence test. Each policy gets its own matched period-zero and period-64 pair. Keep memory policy, core history, B-Fetch training, predictor family, branch penalty, stride and bandwidth fixed within a pair.

## Documentary and executable evidence

At pristine CBP2025 revision `607496629452740887dc1b90a46834cc90dda1e0`, the README describes a window-sized store queue, perfect disambiguation, forwarding one cycle after address generation and store misses buffered after commit. The actual driver computes each instruction's future timestamps in fetch order. Its byte-indexed SQ contains the most recent earlier store's execution/release timestamps. A load searches L1 and joins the per-byte SQ and cache timings. The store path calls L1 at its execution timestamp. The README says commit. Task 3D's independent load-chain replay measured 231 versus 442 cycles when this single lookup moved behind an earlier miss. The pinned pristine executable is the reference for literal upstream comparisons. [Upstream description](https://github.com/ramisheikh/cbp2025/blob/607496629452740887dc1b90a46834cc90dda1e0/README.md#L103-L110) · [Load timing](https://github.com/ramisheikh/cbp2025/blob/607496629452740887dc1b90a46834cc90dda1e0/lib/uarchsim.cc#L510-L553) · [Store timing](https://github.com/ramisheikh/cbp2025/blob/607496629452740887dc1b90a46834cc90dda1e0/lib/uarchsim.cc#L635-L648) · [Forensic reproduction](../../forensic/cache/stores.md)

Task 3A rebuilt the chronological core with conservative issue. Its one-change diagnostic let only disjoint unresolved stores be bypassed. Under perfect core branch penalties, oracle B-Fetch and stride off, the bundled INT p0/p64 pair took 580,223/579,976 cycles with conservative issue and 309,889/308,740 with the diagnostic. Those results describe an earlier executable. The integrated model promotes that independence test into a named, validated policy. [Task 3A sensitivity, raw results and caveats](../simulator/verification/README.md) · [Intervention source](../simulator/verification/store_sensitivity.py)

## One issue decision, two policies

A store enters the unresolved set at fetch. It issues only after its renamed source producers are available, including the base, register offset where present, and store data. AGEN publishes its address and data availability together one cycle after issue. Cache events and AGEN precede new issue grants in each cycle.

| Policy | Predicate applied to a ready load before its LD/ST grant |
|---|---|
| `conservative` | Wait while any older issued or unissued store still awaits AGEN. The predicate reads only sequence identities and readiness. |
| `ideal_disjoint` | For every older unresolved store, the oracle compares the trace byte ranges of the store and the prospective load. Grant eligibility requires **zero overlapping bytes** with every such store. Only this binary independence decision leaves the oracle. |

A one-byte overlap suffices to block the load even if a younger, already ready store would overwrite that byte. The oracle cannot furnish a value, a cache address, a hit prediction, a future completion cycle, or an early store AGEN. A younger store never constrains an older load. Nonempty decoded piece ranges use modular 64-bit addresses. An access can cross an L1 line or the address-space boundary. These constraints apply to both real and oracle lookahead configurations. Perfect core conditional prediction controls redirects. Oracle branch lookahead follows the recorded future branch path. Neither setting selects a memory policy. Correlations induced by the changed issue schedule are ordinary modeled timing effects.

At load AGEN the core searches resident buffered stores from youngest to oldest for each required byte, ignoring younger and unavailable stores. The search and L1 requests run in parallel. The full-SQ path completes one cycle after load AGEN. A partial miss waits for every L1 subline from which any byte is needed and for the SQ search. A fully forwarded subline still performs the modeled tag touch. Timing and first-touch feedback can therefore occur without cache bytes reaching the load. The simulator carries architectural register results from the trace. It models the source and timing of each load byte, without simulating the byte values written to physical memory. The passive event stream identifies the selected source for each byte.

Each store requests write allocation at AGEN for every intersected L1 subline when write allocation is enabled and the cache is timed. It can retire while allocation is outstanding. Release requires both ordered architectural retirement and completion of every requested allocation, in store order. Until release, a retired store can forward. AGEN-time acquisition preserves upstream executable behavior while replacing fetch-order cache mutations with chronological lookup and fill events. An actual core could acquire ownership later. Store queue/write-buffer capacity beyond the finite active window, cache port limits, dirty writebacks and coherence are outside this model. [Chronological event phases](../simulator/ordering.md) · [Ownership and first touch](../simulator/cache.md)

A realizable aggressive alternative could predict dependencies from prior load/store PCs, speculate past selected unknown stores, detect violations once addresses arrive and recover the affected work. Implementing that design would require replay timing, issue bandwidth, dependent invalidation and a policy for wrong-path prefetches and training. The present conservative and idealized configurations bracket two issue rules. Neither predicts the benefit of that unmodeled recovery machinery. B-Fetch still generates addresses from register state and learned block/load metadata. It has no interface to the memory disambiguation oracle. [Project mapping of the Kadjo et al. B-Fetch equations](../../docs/bfetch_design.md)

## Invocations and exposure

The legacy diagnostic command defaults to `conservative` to keep Task 3A's directed replay commands meaningful. Spell out the policy for new experiments. The sealed manifest always contains the effective policy. A v2 request that omits the field expands to `ideal_disjoint`, which the protocol also designates for primary comparisons. The core retains its selected enum at construction. The effective policy and legacy `MEMORY_DISAMBIGUATION` line come from that instance. The diagnostic counter `Loads issued with an unresolved older store` increments once per granted load with at least one older unresolved store. A load waiting several cycles contributes at most one grant.

```sh
make -C cbp2025 -j2 cbp
cbp2025/cbp --memory-disambiguation ideal_disjoint -N cbp2025/sample_traces/int/sample_int_trace.gz
cbp2025/cbp --memory-disambiguation conservative -N cbp2025/sample_traces/int/sample_int_trace.gz
python3 remediation/integration/tests/memory_policy.py cbp2025/cbp
python3 remediation/simulator/tests/store_timeline.py cbp2025/cbp
python3 remediation/integration/tests/memory_mutants.py
```

The generated suite checks actual issue cycles and the youngest eligible producer for each load byte against explicit byte sets. A delayed store source becomes ready at cycle 14 and reaches AGEN at cycle 15. A disjoint load issues at 10 under `ideal_disjoint` and 15 under `conservative`. In the one-byte overlap control both issue at 15. Cold stores in this suite remain buffered through every load AGEN, making byte-source expectations independent of cache replacement. The historical store suite adds write-allocation, cache-delayed completion and terminal pending-store cases. The mutant suite rebuilds separate faulty executables that serialize every load, ignore overlapping stores, or forward the oldest eligible byte. [Policy and byte oracle](tests/memory_policy.py) · [Fault injection](tests/memory_mutants.py) · [Cache/forwarding controls](../simulator/tests/store_timeline.py)

## Integrated policy checkpoint

The following are measured full-trace cycles on the two bundled samples at commit `4870fb29c441e2a63555ac901830ebcd6b7ee3df`. The samples retire 997,301 INT and 997,741 FP macroinstructions. The same clean GCC build supplies all 16 cells. The legacy driver runs from reset through last retirement. The control labeled “none” uses ordinary conditional redirects, perfect indirect prediction and no prefetcher. The oracle pair uses suppressed core branch penalties, stride off and unlimited bandwidth. The TAGE pair uses ordinary conditional redirects, stride on and one LLC block per 20-cycle bucket. B-Fetch uses 4,096 BrTC entries, 2,048 MHT entries, width four and depth 32. This checkpoint precedes the subsequent decoder and native-report milestones. [All commands, raw stdout, identities and bypass counts](evidence/memory-sensitivity.json.gz)

| Bundled sample and control | Ideal disjoint, p0 / p64 | Conservative, p0 / p64 |
|---|---:|---:|
| INT, none | 374,183 | 652,425 |
| FP, none | 224,953 | 527,032 |
| INT, oracle | 309,889 / 308,740 | 580,223 / 579,976 |
| FP, oracle | 169,895 / 169,895 | 478,468 / 478,468 |
| FP, TAGE + stride, W20 | 222,355 / 222,355 | 525,821 / 525,616 |

The no-prefetch controls attribute a large part of absolute runtime variation to the core's issue rule. Of 325,732 INT load uops, ideal disjoint lets 272,127 issue while an older store is unresolved. Loads requiring some cache data number 184,340 with ideal disjoint and 268,456 with conservative issue. These are counts of load uops, including cracked pieces. In the two INT p64 oracle arms, probe issues, first touches and timely cache-data uses are 3,643/4/4 and 3,823/2/2 respectively. The corresponding changes in paired whole-run cycles are −1,149 and −247. A first touch does not assign saved cycles to that memory operation.

The conservative FP TAGE pair changes by −205 cycles despite zero useful probe outcomes. Of 371 issued probes, 282 are redundant and 89 remain resident and untouched at final retirement. Total B-Fetch issues fall from 9,419 to 7,018, LLC-to-memory requests from 1,092 to 1,017, and wrong-path penalty cycles from 293,678 to 292,937. A matched pair measures the combined timing effects of traffic, replacement, arbitration and branch stalls. Individual probes have no observed direct data consumption in this case.

![Cycle timing of disjoint and overlapping loads under both policies](figures/memory-timing.png)

This figure is generated directly from the retained AGEN, issue and completion events. Both panels place store AGEN at 15. With one overlapping byte, both loads access the cache for the other bytes and complete at 67. With disjoint lines, the early and delayed cold loads complete at 63 and 68. The marker and completion positions were checked against all four event streams. [Directed execution records](evidence/memory-policy.json.gz) · [Rendering code](figures/memory_timing.py)

Task 3D's four original store witnesses also run through both policies. Their compressed input hashes match the forensic archive. In the ordered case the store reaches AGEN at 12, retires at 227 and the dependent adjacent-byte load completes at 231. On the independent adjacent-byte input, ideal disjoint admits the load a cycle earlier. On the fully overlapping input, all eight bytes come from sequence 3 and the load completes at 14 while the older miss holds retirement to 227. The three faulty binaries failed on their designated witnesses. [Forensic regression](tests/forensic_stores.py) · [Actual events](evidence/forensic-stores.json.gz) · [Mutant hashes and observed mismatches](evidence/memory-mutants.txt)

To reproduce the milestone measurements, export the immutable source separately from the integration test drivers.

```sh
set -eu
rev=4870fb29c441e2a63555ac901830ebcd6b7ee3df
s=$(mktemp -d)
git archive "$rev" cbp2025 | tar -x -C "$s"
make -C "$s/cbp2025" -j2 cbp
python3 remediation/integration/tests/memory_sensitivity.py "$s/cbp2025" "$rev" "$s/memory.json.gz"
python3 remediation/integration/tests/memory_policy.py "$s/cbp2025/cbp" --evidence "$s/events.json.gz"
python3 remediation/integration/tests/forensic_stores.py "$s/cbp2025/cbp" --evidence "$s/forensic.json.gz"
MPLCONFIGDIR="$s/mpl" python3 remediation/integration/figures/memory_timing.py "$s/events.json.gz" "$s/timing.png"
```

## Cracked vector results and store readiness

An independent little-endian record walk counted 269,417 load records on INT and 282,224 on FP. On 796 INT records the encoded access is 16 bytes and returns two SIMD registers. The saved first result has a nonzero upper half and the second a zero upper half. Original CBP cracks three memory uops and integer-divides 16 by 3, yielding 5 + 5 + 5 bytes. The untouched final byte can change a store-load overlap, forwarding source and cache subline. The integrated decoder partitions the full encoded extent first between destinations, then among each destination's emitted result pieces. These records become 4 + 4 + 8. The mirrored shape, exercised synthetically, becomes 8 + 4 + 4. This independent census found zero non-divisible loads on bundled FP. [Survey input identities and counts](evidence/vector-survey.json) · [Independent record walk](tests/vector_survey.py) · [Decoder-level controls](tests/native_decoder.py)

A corrected byte extent exposed a separate issue across decoding, register renaming and store execution. At native milestone `4ee7d2038ff7bd11155626c90ead6daa980652eb`, the readiness map held the last writing uop per register. In the directed mixed-pair test a four-byte store supplies the high piece of R33. That piece completes at 13, while the low piece waits until 63 for cache data. A subsequent store requiring R33 issued at 13. On a separate vector read-modify-write, the two pieces of one macro erroneously read different input versions and issued at 10 and 11. The fix has every piece read the entering macro's register map. At the final piece it publishes a distinct result chain per destination register. A consumer waits for all contributing pieces to complete. A younger macro overwriting the register replaces its entire old version. A base-update result and a different destination in the same macro remain independently ready. Each emitted uop still consumes its applicable execution grant and receives its own AGEN/writeback where applicable. The retirement denominator counts the final piece once. [Regression at both policies](tests/vector_slices.py) · [Failing static executable events](evidence/vector-before.json.gz)

The CBP trace identifies a whole SIMD source register. It has no opcode, read/write lane mask, execution-port mapping or microcode description. We use whole-register source readiness when matching consumers. The two slices of one logical register can finish at different cycles. This model makes no claim about partial-lane bypass on a particular implementation. The decoder inherits CBP's value-dependent convention of emitting the second SIMD result piece when the traced high 64 bits are nonzero. That convention affects modeled work, including for nonmemory results. It is a competition-model approximation. A hardware study of vector execution would need instruction metadata specifying width independently of result values. The B-Fetch register address path consumes integer register values only.

```sh
python3 remediation/integration/tests/vector_survey.py cbp2025/sample_traces/{int/sample_int_trace,fp/sample_fp_trace}.gz
python3 remediation/integration/tests/vector_slices.py cbp2025/cbp --evidence "$s/vector-result.json.gz"
# With the native ELF built from 4ee7d20
python3 remediation/integration/tests/vector_slices.py "$BASELINE_ELF" --expect-legacy
```

## Final integrated sensitivity

Static ELF `d27e7e68ec72aa35677ce00a9650a1245ace626c67415f4e05a7462d1e2d8a42` from clean source `14b7ada58bd18cd1eb2dd4b59e6a0bf75218952a` passed all 12 vector tests, all 88 original disambiguation cases and eight forensic store replays. These legacy diagnostic cells deliberately reuse Task 3A flags. They use the same executable as native campaign validation, with the legacy boundary through the end of the final retirement cycle. The native snapshots occur inside retirement and have their own schema and evidence. [Final directed vector events](evidence/vector-final.json.gz) · [Sixteen complete static reports and build receipt identity](evidence/memory-final.json.gz)

| Final full bundled sample | Ideal disjoint, p0 / p64 | Conservative, p0 / p64 |
|---|---:|---:|
| INT, none | 374,183 | 652,425 |
| FP, none | 207,687 | 460,386 |
| INT, oracle | 309,889 / 308,740 | 580,223 / 579,976 |
| FP, oracle | 156,924 / 156,924 | 416,728 / 416,728 |
| FP, TAGE + stride, W20 | 205,113 / 205,113 | 457,209 / 457,545 |

The disabled controls isolate the **register rename repair** from prefetching. At the preceding native source, the same decoded FP workload and flags took 224,953 cycles under ideal disjoint and 527,032 under conservative issue. Only the register repair and a rejection guard for malformed branch records changed in the source between these two static ELFs. Both workloads decode to clean EOF. The FP trace has 36,946 nonzero high SIMD results whose destination is also an input. In the earlier model each such second piece could read a register mapping its sibling had just written. INT has zero results of that form. Full INT cycle totals are unchanged even though correct byte coverage and dependencies remain required. The two directed replay classes separately establish the removed false edge and the restored whole-register join. The cycle comparison measures their joint timing effect. [Exact previous no-prefetch controls](evidence/rename-controls.json.gz) · [Encoded result census](evidence/vector-survey.json)

On the final conservative FP TAGE pair the p64 arm takes 336 **more** cycles. Its 371 probes partition into 273 redundant lookups, one unused eviction and 97 untouched resident lines. There is no useful probe feedback or first probe data consumption. All B-Fetch issues increase from 9,556 to 10,257, memory requests from 968 to 1,038, and wrong-path penalty cycles from 251,439 to 252,473. This reverses the sign of the earlier milestone's comparison. Both the controls and raw counter records belong with each numeric result. Neither sample establishes a population effect.

To replay this table, build the specified static candidate and stage a copy of the attested ELF in a pristine source export. Use `--controls-only` and revision `4ee7d2038ff7bd11155626c90ead6daa980652eb` for the prior four controls.

```sh
set -eu
rev=14b7ada58bd18cd1eb2dd4b59e6a0bf75218952a
s=$(mktemp -d)
git archive "$rev" cbp2025 | tar -x -C "$s"
python3 remediation/campaign/build.py --revision "$rev" --predictor tage-sc-l --assets "$s/assets" --out "$s/build.json"
image=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["sha256"])' "$s/build.json")
install -m 700 "$s/assets/$image" "$s/cbp2025/cbp"
python3 remediation/integration/tests/memory_sensitivity.py "$s/cbp2025" "$rev" "$s/memory-final.json.gz" --build-receipt "$s/build.json"
```
