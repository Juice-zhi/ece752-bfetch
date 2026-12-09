# Independent tests at the simulator entry point

A three-instruction trace exposes host-order cache mutation without B-Fetch, branches, I-cache or stores. All three instructions enter at cycle 0. The slow ALU produces R1 four cycles after its grant. The older load depends on R1. The younger load is independent and reads the same cold line. With one LDST lane there is still a free slot when the younger load becomes ready at 10. Its request arrives at 11. The three tag latencies are 1, 3 and 8, and memory takes 40, so the data returns at 63. The older load merges. The audit checkpoint instead commits the older load's cycle-15 request first on the host and returns 67 for the run. Moving the independent load first in trace order produces the negative control. [Fixture and oracle](tests/core_timeline.py) · [Old load access](https://github.com/Aidan-Liaw/ece752-bfetch/blob/0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb/cbp2025/lib/uarchsim.cc#L607) · [Old immediate tag installation](https://github.com/Aidan-Liaw/ece752-bfetch/blob/0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb/cbp2025/lib/cache.cc#L160)

The independent microprogram model scans one architectural cycle at a time. Its state is register readiness, available grants by execution class, absolute data-return times and occupied memory buckets. A restricted address set makes replacement irrelevant. Each source captures its most recent earlier writer by sequence number. One directed case checks an older long-latency writer and younger fast writer to the same register. Their dependent uops become ready at different cycles. Fetch width and window capacity include the entire trace. Eighty generated programs plus four explicit controls cover same-line merging, parallel fills, dependencies, lane pressure and memory transfer periods of 0, 7 and 20. The test compares every uop's grant, AGEN (if applicable), completion and in-order retirement to the executable log. It compares total cycles, misses and loads as well. A second execution with tracing disabled checks identical stdout. At the audit checkpoint 21 of the 84 reports disagree with the oracle. The ordered control and simultaneous disjoint fills both pass. The corrected build matches all 84. The random programs specifically exercise demand execution and fixed, non-aliasing cache geometry. Separate fixtures cover speculative branches, replacements and stores. [Raw checkpoint reports and oracle event lists](evidence/timeline-checkpoint.json.gz) · [Corrected reports and per-uop events](evidence/timeline-corrected.json.gz)

## Feedback replay

The original observer logs the cache resolution timestamp, the host's current fetch cycle, owner, sign and probe bit. The candidate log gives modeled generation cycle, owner and actual gate output. The corrected observer uses separate columns for cache resolution and filter delivery. Tests compare the actual live gate with a separate implementation of the three unsigned word-address hashes, per-bank 3-bit saturation and threshold. Within a cycle all delivered feedback precedes candidate reads and feedback writes preserve emission order. The simulator must neither deliver a callback before its cause nor expose a later cycle's confidence to a current admission. The executable is run twice per case with identical flags and inputs, once without observers. [Replay](tests/gate_timeline.py) · [Original observation patch](../../audit/timing/defer.patch) · [Corrected observer](tests/observe_gates.py)

The immutable single-owner N=1 witness has 177 gates and 138 signed updates. Ordering the observed events by cycle and the specified phase changes 58 live decisions. The bundled INT oracle N=64 witness has 544,049 gates and 3,744 known-owner updates. Our declared phase order changes 43 decisions in that fixed event stream. The original audit's 26 measures the consequence of removing future outcomes only from the host prefix seen by each decision. Both tests identify cycle 60,426 as an incorrect allow for PC 4,316,152. Replaying the fixed event stream cannot predict the changed sequence of new requests, evictions or runtime in a live causal simulator. Full event streams and matched stdout accompany the executable hashes. [Compact checkpoint](evidence/gates-checkpoint-compact.json) · [INT checkpoint](evidence/gates-checkpoint-int.json) · [Audit's two replay estimands](../../audit/timing/README.md)

## Store paths and observation boundary

A separate byte-forwarding fixture varies which older stores cover a load. It checks a full eight-byte match, two independent four-byte stores, one missing half, a younger store, a delayed older store that conflicts or does not conflict, and one load crossing two lines. The inputs and independent expected uop completion times appear together in the test. For example, a store granted at 10 resolves at 11. With all older store addresses known, its younger load may receive a grant at 11, calculate an address at 12 and finish the SQ search at 13. A partially covered load needs the cold line through 63, even though some bytes were buffered. The store at the end of a trace has no subsequent instructions whose retirement would extend the simulation to its L1 tag lookup. Its pending lookup is visible at the observation boundary. The corrected build matches all eight fixtures. [Store fixtures](tests/store_timeline.py) · [Reports and events](evidence/stores-corrected.json.gz)

## Reading and exporting the diagrams

Compare the event flow to the source under test. [Core AGEN, issue, writeback and same-cycle phases](https://github.com/Aidan-Liaw/ece752-bfetch/blob/773a3bfdc48dd0144030ec2d8f9f683312fbe8ac/cbp2025/lib/uarchsim.cc#L233) · [Cache lookup, allocation, merge and data return](https://github.com/Aidan-Liaw/ece752-bfetch/blob/773a3bfdc48dd0144030ec2d8f9f683312fbe8ac/cbp2025/lib/cache.cc#L172) · [B-Fetch cycle tick](https://github.com/Aidan-Liaw/ece752-bfetch/blob/773a3bfdc48dd0144030ec2d8f9f683312fbe8ac/cbp2025/lib/bfetch.h#L201)

[Datapath SVG](diagrams/datapath.svg) · [Editable Mermaid](diagrams/datapath.mmd)

[Control order SVG](diagrams/cycle-order.svg) · [Editable Mermaid](diagrams/cycle-order.mmd)

[Timing SVG](diagrams/same-line.svg) · [Editable WaveDrom](diagrams/same-line.json)

The datapath shows data and ownership paths. Its arrows carry no extra cycle delays. The control diagram orders work within a cycle. The timing diagram uses explicitly labeled, nonuniform columns for the two-load witness. The observed issue and AGEN cycles, the configured tag and memory latencies and the executable's observed completion cycles give the two return times. The corrected trace gives ISSUE at 10 for uops 0 and 2, AGEN at 11 for uop 2, ISSUE at 14 and AGEN at 15 for uop 1, and both completions at 63. The memory start labels follow from the tag latencies. An independent cache-side observer subsequently confirmed the corrected memory start at 23, the L1 fill at 63 and the merge at 16. The checkpoint start at 27 is derived from its later allocating request. [Cache and core events](evidence/cache-figure.json) · [Machine check of the timing labels](tests/check_cache_figure.py) A physical design still needs a bounded issue queue, store address checks, store-byte selection, finite pending-miss storage, return ports and ordered feedback write capacity.

The Mermaid exports use explicit fill/stroke colors so ordinary SVG/PDF readers preserve labels and connectors. The first export used CSS variables and rendered both boxes and labels black in Inkscape. Replacing the variables with their configured colors made the arrowheads and text visible. The three final Inkscape rasterizations were visually inspected, including the rightmost cycle and lower caption of the timing figure. Regenerate from the repository root using the same dependency versions as the audit. [Tool versions](../../docs/retry/diagrams/README.md) · [Renderer](diagrams/render.py)

```sh
tools_dir=$(mktemp -d)
npm install --prefix "$tools_dir" --no-audit --no-fund \
  mermaid@11.17.2 jsdom@26.1.0 beautiful-mermaid@1.1.3 wavedrom-cli@3.2.0
python3 remediation/simulator/diagrams/render.py "$tools_dir/node_modules" "$tools_dir/rendered"
for svg in remediation/simulator/diagrams/*.svg; do
  cmp "$svg" "$tools_dir/rendered/$(basename "$svg")"
done
```

## Reproduce the checkpoint negative controls

```sh
base=0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb
scratch=$(mktemp -d)
for build in clean observed; do
  mkdir "$scratch/$build"
  git archive "$base" cbp2025 | tar xf - -C "$scratch/$build"
done
patch -d "$scratch/observed" -p1 < audit/timing/defer.patch
make -C "$scratch/clean/cbp2025" -j2 cbp
make -C "$scratch/observed/cbp2025" -j2 cbp
python3 remediation/simulator/tests/core_timeline.py "$scratch/clean/cbp2025/cbp" --checkpoint
python3 remediation/simulator/tests/gate_timeline.py "$scratch/clean/cbp2025/cbp" \
  "$scratch/observed/cbp2025/cbp" --checkpoint --raw "$scratch/evidence"
```

## Reproduce the corrected tests

```sh
scratch=$(mktemp -d)
for build in clean observed; do
  mkdir "$scratch/$build"
  git archive 773a3bfdc48dd0144030ec2d8f9f683312fbe8ac cbp2025 | tar xf - -C "$scratch/$build"
done
python3 remediation/simulator/tests/observe_gates.py "$scratch/observed/cbp2025"
make -C "$scratch/clean/cbp2025" -j2 cbp
make -C "$scratch/observed/cbp2025" -j2 cbp
python3 remediation/simulator/tests/core_timeline.py "$scratch/clean/cbp2025/cbp"
python3 remediation/simulator/tests/store_timeline.py "$scratch/clean/cbp2025/cbp"
python3 remediation/simulator/tests/gate_timeline.py "$scratch/clean/cbp2025/cbp" \
  "$scratch/observed/cbp2025/cbp" --raw "$scratch/evidence"
```

The corrected compact run observed 177 gates and 138 updates. The bundled run observed 873,555 gates and 2,154 updates. In both, the actual gate decision matched the chronological replay every time, with zero backwards steps in the combined feedback-and-candidate stream. See the corrected reports for the exact final executable identity and event counts. [Compact corrected](evidence/gates-corrected-compact.json) · [INT corrected](evidence/gates-corrected-int.json)

## Simultaneous request and feedback controls

The independent arbiter sees each eligible demand or queue head that actually reaches the LDST scheduler and the issued identities. The first capacity refusal stops the driver's search within that class. A refused head therefore supplies enough information to compute winners at the modeled width. We independently sort the eligible stream by demand, stride and B-Fetch and take up to the number of configured lanes. For demands we match grants against the following cycle's AGEN events to exclude ALU work. In a stable synthetic stream at cycle 75, demand uop 140 and both prefetchers are ready. One lane serves the demand. With two lanes the stride request for address 16,838,656 also issues. The B-Fetch request for 16,850,944 waits in both cases. The test asserts full stdout equivalence for the intact observer. In a separate executable it deliberately reverses only stride/B-Fetch priority and requires the independent oracle to detect incorrect grants. The priority mutant disagrees at 153 cycles with one lane and three cycles with two lanes. [Arbitration test](tests/issue_arbitration.py) · [Control evidence](evidence/issue-arbitration.json.gz) · [Priority mutation](evidence/issue-arbitration-mutant.json.gz)

A third corrected gate test uses the same 1,802-instruction compact workload with fetch width 2, a 64-entry window and one-cycle memory. It requires a gate whose threshold result depends on a same-cycle signed write. This explicit tie case complements the two original future-information workloads. [Same-cycle gate observation](evidence/gates-corrected-same-cycle.json)

To rerun the arbitration mutation after setting up the corrected builds above, use the same corrected source revision for all three executables.

```sh
python3 remediation/simulator/tests/issue_arbitration.py "$scratch/clean/cbp2025/cbp" \
  "$scratch/observed/cbp2025/cbp"
mkdir "$scratch/reverse"
git archive 773a3bfdc48dd0144030ec2d8f9f683312fbe8ac cbp2025 | tar xf - -C "$scratch/reverse"
python3 remediation/simulator/tests/observe_gates.py "$scratch/reverse/cbp2025" --swap-arbitration
make -C "$scratch/reverse/cbp2025" -j2 cbp
python3 remediation/simulator/tests/issue_arbitration.py "$scratch/clean/cbp2025/cbp" \
  "$scratch/reverse/cbp2025/cbp" --mutant
```
