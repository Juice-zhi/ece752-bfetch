# TAGE directed verification

From the repository root, run the matrix with a native C++17 compiler. The driver retrieves the precise old header from Git, compiles temporary test executables, compares complete stdout across fresh processes, and checks the failure location for each injected fault.

```sh
python3 remediation/predictors/tests/tage_verify.py --memcheck --record /tmp/tage-directed.json.gz
gzip -dc /tmp/tage-directed.json.gz | python3 -m json.tool
```

Drop `--memcheck` for native builds plus ASan/UBSan on systems without Valgrind. For a private Valgrind installation the driver supports `VALGRIND`, `VALGRIND_LIB`, `AUDIT_LOADER` and `AUDIT_LIBRARY_PATH`. The recorded run used the following command from the repository root.

```sh
v=/workspace/work/frozen/tools/usr
VALGRIND_LIB="$v/libexec/valgrind" VALGRIND="$v/bin/valgrind" \
AUDIT_LOADER="$v/lib/x86_64-linux-gnu/ld-linux-x86-64.so.2" \
AUDIT_LIBRARY_PATH="$v/lib/x86_64-linux-gnu" \
python3 remediation/predictors/tests/tage_verify.py --memcheck \
  --record remediation/predictors/evidence/tage/directed.json.gz
```

[Complete commands, diagnostics, toolchain, source and binary checksums](directed.json.gz) · [Driver](../../tests/tage_verify.py) · [Original-header witness](../../tests/tage_before.cc) · [Corrected-header test](../../tests/tage_states.cc) · [Semantic serializer](../../tests/tage_digest.h)

## Observed transitions

The test seeds a representable high-confidence way-zero entry to force the particular random draw. A different conditional supplies the architectural lookup immediately before the private prediction. Both entries, the seed and the scratch index are directly observable.

| Event or sequence | Measured result |
|---|---|
| Original lookup and push | Architectural bimodal index 38 → 1004, architectural seed 0 → 8589934594, architectural loop iteration stays 1, private iteration 1 → 2 |
| Original setup after activity | Two fetch checkpoints and the changed seed survive setup |
| Corrected lookup and push | Architectural snapshot stays equal after begin, private lookup, push and destruction. Only the private seed advances to 8589934594 and its iteration to 2 |
| Interrupt private walk with real indirect branch | The first and second private draws agree with an independent unsigned-arithmetic recurrence, ending at 8589934594 then 18013676946587483 |
| Run identical branch transitions through architectural and speculative hooks | The 15 conditional predictions match. All 25 semantic history hashes match across conditional loop, direct, and indirect branches |
| Two younger/older resolution orders, distinct loop entries | Late correction invalidates the older entry and preserves the younger iteration of 2 in both orders |
| Two consecutive fetches hit the same entry, younger resolves first | Initial iteration 1 advances to 3. After older correction/replay the entry has iteration 1, trip count 0, confidence 0 and age 0 |
| Shadow off/on, synthetic schedule | 192 paired branch directions and 576 paired architectural snapshots match after prediction, history update and resolve |
| Dirty reset | After training, an outstanding prediction, and deliberate state changes to hard-to-hit cells, setup reproduces the whole cold snapshot |

The directed stream mixes loop repetitions and exits with other PCs, forward fall-throughs and backward taken destinations. Extra observer walks cycle through depths 0, 1, 4, 17 and 32 and can push outcomes different from their own guesses. The paired architectural hooks receive identical inputs. The model here has no simulated clock. The order summarized above describes API calls. The bundled-trace tests exercise the actual simulator scheduler separately.

## What is compared

The semantic history digest covers global bits, circular cursor and ring, path, all three folded-history banks and their folding parameters, three local-history arrays, iteration count and history, all loop-entry fields, chooser and stream seed. The table digest traverses both physical tagged arrays, the entire bimodal table, geometry and bank enablement, alternates, usefulness clock, bias arrays, all seven GEHL families, threshold and weight arrays, and chooser counters. The scratch digest includes the complete index and tag arrays, loop lookup, alternate, confidence, intermediate direction and sum. Checkpoint digests sort prediction IDs and include each saved history plus the ordered correction/replay log, with its before-image, direction, chooser and stream inputs. The test checks the arrays behind every GEHL row pointer and tagged-bank mapping by identity.

Scalar values are fed least-significant byte first in their declared widths. Digests exclude padding and allocator addresses. These are FNV-1a regression fingerprints for the tested single-architecture x86-64 builds. Direct field checks on keys, directions, iteration counts, random draws and retired checkpoints supplement the fingerprints.

The regression uses GCC at O0, O2 and O3, including an optimized NDEBUG build, combined address and undefined-behavior sanitizers, and Memcheck with undefined-value origins enabled. Three separate O2 processes use glibc `MALLOC_PERTURB_` values 0, 85 and 170. The fault controls compile two disposable variants of the current predictor. Copying a walk's seed back at push changes the architectural seed. Copying walk scratch to fetch scratch during prediction changes metadata before any private push. Each is required to fail the corresponding state-boundary assertion.

Production issues a single architectural TAGE instance in the adapter. The fixture covers several private contexts associated with that instance. It uses a legal initial loop state and short directed streams to exercise ownership, without assigning a frequency to any of these events on workloads.

## Independent history reference

A second test keeps every inserted bit in chronological order and recomputes each folded word by XORing the original bits at positions given by age modulo fold width. Its path and local-history reference uses arithmetic recurrences and the declared CBP geometry. It checks all 4,096 physical ring slots and 108 folded values at 41 points along 4,500 branches, across two complete ring wraps. The cursor starts at a ring-aligned boundary corresponding to the original signed minimum. The first insertion crosses it. The stimulus includes 64-bit PCs and all three branch kinds used by the adapter.

```sh
g++ -std=c++17 -O2 -g -fsanitize=undefined -fno-sanitize-recover=all -Icbp2025 \
  remediation/predictors/tests/tage_folds.cc -o /tmp/tage-folds
/tmp/tage-folds
```

[Chronological reference](../../tests/tage_folds.cc) · [Recorded result](folds.out)
