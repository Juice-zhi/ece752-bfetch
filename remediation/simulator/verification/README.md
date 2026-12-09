# Matched full-simulator validation

The comparison uses all bundled traces, named individually, plus deterministic single-owner test traces. The native target is the checked-in TAGE-SC-L simulator. Validation never submits a campus job. Each source/build/trace/option cell starts a fresh executable twice. The collector checks its final architectural instruction count, EOF, selected stride and perfect-core modes, period, retry cadence, exit and full-output repeat equality. Each compressed record contains exact build arguments and console output, source revision and subtree identity, ELF identity, input hashes (compressed and decoded), simulator arguments, raw stdout, stderr and exit status. Temporary directory paths in logs change between runs.

The `stable` input is the audit's **change-then-stable** training loop, the `changing` negative control keeps varying the displacement, and `compact` is the shorter loop used in the future-feedback investigation. A `-b` cell makes core fetch perfect even if the architectural lookahead is a separate predictor. The `tage-real` and `tage-stride-W20-real` cells exercise real branch recovery, TAGE lookahead, and unlimited or 20-cycle-bucket memory service respectively. Mode, prefetchers and bandwidth stay fixed across each p0/p64 pair. W20 is an aligned one-block-per-bucket approximation. Pairs compare the same complete trace at the same start/reset condition. All cycles in this directory are full-run simulator cycles. There is no aggregate speedup estimand or trace-population inference.

The offline comparison also checks exact end-of-trace conservation for each issued probe. Its outcome is one delivered first-touch or unused event, one pending feedback message, one redundant lookup, one unresolved lookup, or one still-untouched pending/resident owner. It also reconciles all eligible and queued probes, including queue occupancy and expiration. These identities hold across the handoff from queue to cache and through EOF.

## Publication identity

GitHub rejected the initial push under GH007 email privacy protection. The published checkpoint chain uses the project's existing no-reply address. Every implementation checkpoint retains its original tree, parent order, timestamps and message. The raw receipts retain the commit identity recorded at execution. The executable source identified as `8079750fdc7740eae6ca6eeb91078636c0d7a178` in the receipts is available at [published commit 773a3bf](https://github.com/Aidan-Liaw/ece752-bfetch/commit/773a3bfdc48dd0144030ec2d8f9f683312fbe8ac). Both have root tree `8ff13a6eec60a1cb4dd93101f0c1c9cd425645e7` and simulator subtree `35143b1a2a61353f29c9c0ee62d83441dc022798`. The offline verifier resolves the published object and compares the subtree and executable hashes with the original records.

## Recreate in a clean clone

Run from repository root with Python 3.12, GNU Make, C++17 and zlib development headers. Fresh temporary build directories prevent local ignored objects from changing the executable.

```sh
v=remediation/simulator/verification
scratch=$(mktemp -d)
old=0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb
new=773a3bfdc48dd0144030ec2d8f9f683312fbe8ac
python3 "$v/trace_pairs.py" collect "$old" "$scratch/old.jsonl.gz"
python3 "$v/trace_pairs.py" collect "$new" "$scratch/new.jsonl.gz"
python3 "$v/trace_pairs.py" compare "$scratch/old.jsonl.gz" "$scratch/new.jsonl.gz" > "$scratch/pairs.csv"
python3 "$v/diagnostics.py" "$old" perturb "$scratch/old-heap.json.gz"
python3 "$v/diagnostics.py" "$new" perturb "$scratch/new-heap.json.gz"
python3 "$v/diagnostics.py" "$new" asan "$scratch/new-sanitized.json.gz"
python3 "$v/diagnostics.py" "$old" memcheck "$scratch/old-memcheck.json.gz"
python3 "$v/diagnostics.py" "$new" memcheck "$scratch/new-memcheck.json.gz"
```

Memcheck needs Valgrind and matching dynamic-loader debug symbols. In the validation environment, system glibc is 2.41-12+deb13u4. For Memcheck only, the extracted loader/debug pair is Debian glibc 2.41-12+deb13u5 with Valgrind 3.24.0-3. For this private runtime, copy the loader's build-ID debug file into the loader directory's `.debug/` under the file's original `*.debug` basename. The audit recorded the three package hashes and directories. The validity control is the same reporting defect's observable origin on the pristine checkpoint using the same tools and input. The ordinary heap-perturbed runs use the host libc. [Packages and setup](../../../audit/predictors/README.md)

The ASan/UBSan build uses `-O1 -g1 -fsanitize=address,undefined -fno-omit-frame-pointer`. Both instruments halt on the first error. Leak detection is enabled. Each of its two INT samples runs all 997,301 architectural instructions. Memcheck separately traces uninitialized reads on the first 10,000 FP instructions, with prefetch off and with TAGE lookahead. Allocator fill values 0, 85 and 170 test initialization under normal optimized code. Predictor-private state isolation and RUNLTS initialization belong to Task 3B. Neither dynamic tool can establish predictor isolation by itself.

The sanitized ELF SHA-256 was `04437f730f27a068bac5817feabc1869d0816eec65928dac280f667da64594a5`. Both full INT reports (perfect-core oracle p64 and realistic TAGE + stride W20 p64) were byte-identical to their respective native reports and each exited zero with empty stderr. [Full sanitizer commands, output and executable identity](corrected-sanitized.json.gz)

## Diagnostic interventions

```sh
v=remediation/simulator/verification
new=773a3bfdc48dd0144030ec2d8f9f683312fbe8ac
python3 "$v/probe_handoff.py" "$new" "$scratch/handoff.json.gz"
python3 "$v/store_sensitivity.py" "$new" "$scratch/alias-oracle.json.gz"
```

The handoff test supplies one static load with a stable address pattern and a blocked initial filter (`filterinit=0,probe=64`). It checks for one issued and useful retry and one recovered owner subsequently accepted by the ordinary gate. A temporary change that clears the origin bit must violate issued/outcome conservation while preserving the complete architectural report after excluding the retry instrumentation rows. A second temporary change directs training to a different static PC. That mutation preserves event-count conservation, so the test separately requires the original owner's later ordinary pass. The program checks the native target through its normal fetch, issue, cache, feedback and EOF paths.

The store intervention changes only the scratch build's unknown-older-store admission test. It lets a load bypass an older store with an unresolved address if a trace oracle can establish disjoint byte ranges. Overlapping loads must still wait. This tests sensitivity to the conservative, causal model's unknown-address stall. Trace address knowledge in this diagnostic would require an oracle. The matched pristine and intervention executables share source inputs and run the same six bundled configurations.

The clean checkpoint executable (`a56f087f7b116398680eba21d418deb3e59ce548e1c7d869d66a48d94363a146`) reproduces the complete archived perfect-core oracle stdout on both full samples at both periods. The clean corrected native ELF (`6c961a5da3ccb1e91bc00b094eebaf51a58e5b03741cb0892d86940c33402798`) has the same hash in the trace-pair, Memcheck, allocator-fill and pristine-handoff builds. The build logs identify GCC 14.2.0, GNU Make 4.4.1 and C++17. The two loaded executables and every generated input can be rebuilt from the reported source revisions. The historical stdout archive serves as an additional input/binary/configuration control. [Pristine build and reports](checkpoint.jsonl.gz) · [Archived comparison](../../../audit/verification/revised.jsonl.gz)

The FP prefix exposes the checkpoint's uninitialized wrong-path accumulator in a configuration with zero possible charged redirect cycles. At allocator fills 0, 85, and 170 its output is 0, 12297829382473034410, and 6148914691236517205 in both B-Fetch modes. The corrected runs give zero in all six cases with identical full stdout within each mode across the fills. Memcheck flags three error contexts on each old run and zero contexts on each corrected run. Both corrected runs have zero definitely, indirectly or possibly lost bytes. [Checkpoint heap controls](checkpoint-perturb.json.gz) · [Corrected heap controls](corrected-perturb.json.gz) · [Checkpoint origins](checkpoint-memcheck.json.gz) · [Corrected Memcheck](corrected-memcheck.json.gz)

In the handoff witness at period 64 the correct configuration issues 116 B-Fetches with one retry that receives useful feedback and subsequently reopens the ordinary gate, taking 15,332 cycles. Clearing the cache handoff's probe bit yields the same 116 issues, cycle count and architectural report while reporting zero retry outcomes. Replacing the owner still accounts for both probes and their outcomes, but the correct owner never reopens, only two B-Fetches issue and the run takes 18,496 cycles. [Raw handoff interventions, ELFs and build logs](probe-handoff.json.gz)

## Measured outcomes on the bundled traces

Each row is one complete input, using the same binary for both periods and full architectural instruction counts (INT 997,301 and FP 997,741). A negative difference means fewer cycles at period 64. The old values come from fresh clean-build runs. The two repeats in each cell agreed on the entire report.

| Input and configuration | Checkpoint p0 | Checkpoint p64 | Corrected p0 | Corrected p64 | Corrected p64 minus p0 | Corrected p64 probes issued / useful |
|---|---:|---:|---:|---:|---:|---:|
| INT oracle, perfect core | 309,105 | 308,240 | 580,223 | 579,976 | −247 | 3,823 / 2 |
| INT TAGE, realistic core | 334,355 | 334,051 | 616,401 | 616,120 | −281 | 1,524 / 1 |
| INT TAGE + stride, realistic, W20 | 336,799 | 336,759 | 587,338 | 586,898 | −440 | 1,569 / 3 |
| FP oracle, perfect core | 156,338 | 156,338 | 478,468 | 478,468 | 0 | 773 / 0 |
| FP TAGE, realistic core | 197,042 | 197,042 | 529,366 | 529,366 | 0 | 453 / 0 |
| FP TAGE + stride, realistic, W20 | 195,307 | 195,307 | 525,923 | 525,923 | 0 | 324 / 0 |

The INT oracle p64 row's 3,823 probes reconcile to 3,110 redundant requests, 2 useful first touches, 257 unused evictions and 454 untouched resident owners at EOF. Both first touches supply timely cache bytes to loads here. Under TAGE without stride the single first touch supplies *late* cache data. Under TAGE with stride and finite bandwidth, probed LLC transfers accrue 1,362 bucket-wait cycles. Multiple competing demands can overlap such waits. An individual useful event does not assign the run's net cycle difference to a particular load.

The large increases in absolute cycles persist with both prefetchers off. INT changes from 368,526 to 652,480 cycles and FP from 196,936 to 529,052. The disjoint-address oracle intervention reduces the corrected times to 374,165 and 223,600 respectively without changing cache, predictor or scheduler code. In the same INT perfect-oracle p0/p64 pair it yields 309,889/308,740. FP TAGE + stride W20 yields 222,120/222,120. This isolates the sensitivity to waiting for unresolved older store addresses and the downstream changes it causes. For example, the fraction of FP loads requiring at least one cache byte rises from 57.38% to 93.66% across implementations at TAGE + stride W20 p64. The remaining difference includes the revised tag/fill timeline, split-line traffic, execution arbitration and resolved-history prediction. This experiment does not identify separate numerical contributions from those coupled changes. A hardware design that uses address prediction, speculative load issue and violation replay would need its own evaluation.

The change-then-stable loop at p64 still records two probes, one late data response, one unused eviction and one recovered PC later passing. Cycles are 18,552 at p0 and 17,180 at p64 on both implementations. The always-changing negative control gains zero cycles and records two unused probes. The compact loop's corrected p0/p1/p64 times are 6,046/5,106/6,006. P64 has two unused probes and zero useful first touches even though the run finishes 40 cycles earlier than p0. The passively observed LLC demand address sequence is identical across the pair. At cycle 4,532, the one classification that changes is the lookup of byte address 17,334,272. P0 allocates a memory miss, while p64 hits the LLC copy owned by the probe from PC 4,128, submitted to the LLC at 4,451. The difference is the configured 40-cycle memory latency. Both complete stdout reports match their uninstrumented controls. [Exact two cache event streams and matching reports](compact-llc.json.gz)

[Complete corrected reports](corrected.jsonl.gz) · [Tabulated old/new results](pairs.csv) · [Oracle intervention records](store-sensitivity.json.gz) · [Gate and execution reference models](../event-verification.md)

Reproduce this final LLC observer on the exact corrected ELF and verify all archived records from repository root.

```sh
v=remediation/simulator/verification
old=0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb
new=773a3bfdc48dd0144030ec2d8f9f683312fbe8ac
scratch=$(mktemp -d)
git archive "$new" cbp2025 | tar xf - -C "$scratch"
make -C "$scratch/cbp2025" -j2 cbp
python3 "$v/lower_hit.py" "$scratch/cbp2025/cbp" "$v/corrected.jsonl.gz" "$scratch/lower.json.gz"
python3 "$v/check_records.py"
```
