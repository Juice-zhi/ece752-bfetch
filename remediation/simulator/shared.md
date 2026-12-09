# Operand timing, reporting and simulator inputs

## Defects and causal interpretation

| Audit checkpoint | Correction | Discriminating observation |
|---|---|---|
| [A guard reused for B and C in the load query](https://github.com/Aidan-Liaw/ece752-bfetch/blob/0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb/cbp2025/lib/uarchsim.cc#L187-L218) and [normal execution](https://github.com/Aidan-Liaw/ece752-bfetch/blob/0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb/cbp2025/lib/uarchsim.cc#L548-L578) | Enumerate each valid A/B/C register before renaming the destination. Capture each dynamic producer identity, including distinct producers of different sources. At issue, read the captured producers' completion status. Architectural zero has no producer. The former speculative load-cycle estimate is gone. The optional value prediction cache classifier queries resident state at prediction time. | Moving the only four-cycle dependency behind r65 used to remove 123 cycles from a chain. The corrected real trace reader, rename, issue and completion paths give equal timing for all three placements. |
| [ARF 32-record lookup](https://github.com/Aidan-Liaw/ece752-bfetch/blob/0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb/cbp2025/lib/bfetch.h#L544-L555) | The bound was explicit, but the entries mixed pending and executed values. Earlier reservations could evict the only available value before any younger writeback. With chronological writeback, a 32-entry integer ARF holds one completed value plus validity and dynamic age per register. A late older result cannot supersede a younger completed write. | Lookup sees the old value while 32 younger writes remain pending. A reverse-age stream of completions leaves the highest sequence visible. Removing the age check fails. |
| [Signed loop-delta multiplication](https://github.com/Aidan-Liaw/ece752-bfetch/blob/0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb/cbp2025/lib/bfetch.h#L617-L623) | Store address differences and multiply visit counts modulo 2^64. The trace carries a 64-bit address field. RPT stride differences also use its unsigned width. | A delta of 2^62 multiplied by two previously triggered UBSan. The corrected path agrees with a wide-integer reference through queue issue. |
| [Uninitialized reporting scalar](https://github.com/Aidan-Liaw/ece752-bfetch/blob/0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb/cbp2025/lib/uarchsim.h#L177) | Initialize wrong-path cycles to zero. Reconcile epoch instruction/cycle totals. Apply zero-denominator reporting consistently. | Under ideal branch control, changing the glibc allocation fill altered the checkpoint's CycWP alone. The corrected synthetic reports agree byte-for-byte. |
| [Argument decoding and silent exits](https://github.com/Aidan-Liaw/ece752-bfetch/blob/0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb/cbp2025/lib/cbp.cc#L70-L358) | Validate whole option tokens, domains, exact list lengths and geometry before constructing the model. Fail for unknown options and knobs. The unsigned retry period retains its full range. | Directed CLI tests include malformed values, impossible cache geometry, out-of-range signed destinations and positive boundary controls. |
| [Archive order-only dependency](https://github.com/Aidan-Liaw/ece752-bfetch/blob/0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb/cbp2025/Makefile#L42-L63) | Both simulator link targets depend on lib/libcbp.a. The recursive make checks the library; compiler-generated dependency files cover transitive includes in both directories. Migrated objects without dependency metadata rebuild. | Mutations in a source and a header propagate marker strings into the final ELF using ordinary make. A linker-only change removes the ELF build ID. An optimizer change recompiles both predictor and simulator objects. Following an unmodified build leaves the ELF mtime alone. |
| [Trace opening and EOF](https://github.com/Aidan-Liaw/ece752-bfetch/blob/0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb/cbp2025/lib/trace_reader.h#L396-L409) and [first PC read](https://github.com/Aidan-Liaw/ece752-bfetch/blob/0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb/cbp2025/lib/trace_reader.h#L698-L705) | Fail on open errors, partial fields and gzip decompression errors. Accept EOF at an instruction boundary. Drain through the core’s finish hook before calling predictor teardown and printing. | A missing file, partial PC, partial payload and truncated gzip footer exit with failure. A valid empty gzip stream finishes. |

The forensic witnesses and original commands can be replayed independently. [Operand audit](../../audit/timing/README.md) · [ARF](../../audit/hardware/arf.txt) · [EA and parser](../../audit/retry/README.md) · [Allocator](../../audit/predictors/README.md) · [Build](../../audit/verification/incremental.txt)

A physical scheduler would need tags or an equivalent structure for multiple live writers to each register, wakeup/select capacity for ready operations and adequate result delivery ports. The age test in the ARF needs a meaningful ordering across sequence wrap in a bounded implementation. This simulator uses dynamic 64-bit sequence numbers. The ARF retains one completed result per integer register. The instruction window carries pending producers. The oracle branch mode and explicitly requested value-prediction modes have different information contracts. The ordinary scheduler gains no oracle load latency from this change.

## Observable contracts

- The full-run instruction count counts completed trace macro-instructions (the last piece at fetch). IPC uses that count divided by cycles through final retirement. Branch and observability counters do not control resource admission. Read the real full-run counts alongside rates.
- An epoch boundary occurs at the first actual fetch of the next instruction after a full epoch. This puts drain cycles for an exact multiple of the epoch size into the last populated epoch. Bounded-rate summaries with zero denominator print zero and include their raw population. An empty input has zero epochs. A nonempty per-epoch row can have zero cycles when two boundaries fall in one modeled cycle. Direct-conditional rows use conditional misses for MPKI and the average wrong-path-cycle denominator. CycWP itself counts actual redirect penalties. Ideal branch control can record conditional prediction errors while giving them zero penalty.
- [Inherited suffix code](https://github.com/Aidan-Liaw/ece752-bfetch/blob/0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb/cbp2025/lib/bp.cc#L240-L352) kept an extra epoch when it reached the target exactly. The corrected 10M, 25M and last-half rows include the smallest suffix of whole epochs covering the target or the full run if shorter. Last-half targets round odd totals up. A partial suffix within an epoch is unavailable. Keep the existing section names for parsing and take the printed instruction and cycle totals as the actual denominator.
- Paths with no trace, missing option values or malformed controls exit nonzero. Scalar and keyed options accept repeated assignments in argument order. The last assignment is effective. The filter sum ranges from 0 to 21; a threshold above 21 intentionally permits a permanently suppressed negative control. The width and table entry counts must fit positive int. A depth of zero is valid; the maximum supported depth is 64. The confidence gate is finite and in [0,1]. The filter initial value is in [0,7]. Shadow modes require oracle lookahead.
- Zero execution width means unlimited lanes; zero fetch width/branch count separately remove their fetch limits. Window size and epoch length must be positive. The public cache-size field is a base-2 exponent. A set holds a whole number of lines and the cache must realize the exact capacity. Each lower line must cover an upper fill; the active I-cache uses L2. A stride/B-Fetch run uses a 64-byte L1D because its candidate and duplicate logic encodes that granularity. Zero cache lookup and memory latency remain supported. A zero memory period disables the bandwidth limit.
- Expanded compile and link commands are recorded per directory. Changing compilers, optimizer, debug flags, linker flags or libraries rechecks the corresponding outputs. A replacement toolchain at the same executable path still requires a clean build for provenance. RUNLTS still requires the team-modified sources. Check a fresh ELF hash when pairing runs. Structural trace assertions still assume the documented CBP trace format.

## Reproduce

From the repository root with g++ supporting C++17, GNU make, zlib and Python 3:

```sh
make -C cbp2025 clean
make -C cbp2025 -j2 cbp
sha256sum cbp2025/cbp
python3 remediation/simulator/tests/components.py
python3 remediation/simulator/tests/shared.py cbp2025/cbp --raw /tmp/shared-native.json.gz
python3 remediation/simulator/tests/incremental.py cbp2025
```

Rebuild the historical positive controls in a separate directory:

```sh
ref=$(mktemp -d)
git archive 0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb cbp2025 | tar -x -C "$ref"
make -C "$ref/cbp2025" -j2 cbp
python3 remediation/simulator/tests/checkpoint_shared.py "$ref/cbp2025/cbp" /tmp/shared-checkpoint.json.gz
```

[Raw checkpoint runs](evidence/shared-checkpoint.json.gz) · [Checkpoint summary](evidence/shared-checkpoint.txt) · [Corrected runs](evidence/shared-native.json.gz) · [Corrected summary](evidence/shared-native.txt) · [ASan, UBSan and three independent mutant interventions](evidence/shared-components.txt) · [Incremental build and injected marker results](evidence/shared-incremental.txt)

The 32-instruction slow ALU chain at the checkpoint took 138/15/15 cycles for A/B/C. Under the corrected model each dependent placement takes 138 cycles on the slow ALU and 138 using the directed perfect-cache load chain. Removing the dependency takes 15 and 17 cycles respectively. The component reference checks 648 combinations of slots, validity, register class, architectural zero and earliest issue time, and 130 full-domain address calculations against 128-bit arithmetic. These are synthetic reachability and equivalence checks. The two bundled samples do not contain the original B/C-behind-zero pattern counted by the audit. [Audit trace scan](../../audit/simulation/operand-count.txt)

The 61 native positive and negative invocations above used ELF SHA-256 `6c961a5da3ccb1e91bc00b094eebaf51a58e5b03741cb0892d86940c33402798`. The nine checkpoint interventions used `a56f087f7b116398680eba21d418deb3e59ce548e1c7d869d66a48d94363a146`. The clean build with the command-tracking Make rules matches the clean frozen implementation byte-for-byte. Use the following scoped diff to inspect source changes from the checkpoint.

```sh
git diff 0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb bf477e763dd343f28b6777cbd782ed057a8085a4 -- \
  .gitignore cbp2025/Makefile cbp2025/build-options.mk cbp2025/lib/Makefile \
  cbp2025/lib/{cbp.cc,bp.cc,operand_readiness.h,uarchsim.h,uarchsim.cc,bfetch.h,stride_prefetcher.h,trace_reader.h,gzstream.cc}
```

[Ready sources at rename](https://github.com/Aidan-Liaw/ece752-bfetch/blob/773a3bfdc48dd0144030ec2d8f9f683312fbe8ac/cbp2025/lib/uarchsim.cc#L173) · [Writeback age check](https://github.com/Aidan-Liaw/ece752-bfetch/blob/773a3bfdc48dd0144030ec2d8f9f683312fbe8ac/cbp2025/lib/bfetch.h#L204) · [Modular EA](https://github.com/Aidan-Liaw/ece752-bfetch/blob/773a3bfdc48dd0144030ec2d8f9f683312fbe8ac/cbp2025/lib/bfetch.h#L737) · [Epoch summaries](https://github.com/Aidan-Liaw/ece752-bfetch/blob/773a3bfdc48dd0144030ec2d8f9f683312fbe8ac/cbp2025/lib/bp.cc#L282) · [Command fingerprints](https://github.com/Aidan-Liaw/ece752-bfetch/blob/bf477e763dd343f28b6777cbd782ed057a8085a4/cbp2025/build-options.mk)
