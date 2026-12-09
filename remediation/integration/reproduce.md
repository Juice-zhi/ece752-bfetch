# Reproduce the integrated checks

Use a clean Linux x86-64 checkout with the five input commits. The receipts record the exact compiler, Make, linker inputs, package inventory and effective settings. The release simulator source is `87cf77515f15b5d6e60233d688e534cb81ee90fc`. Use the current integration branch for the validation scripts. Each new result directory is private scratch. None of these commands submits work to a scheduler.

```bash
set -euo pipefail
SRC=87cf77515f15b5d6e60233d688e534cb81ee90fc
W=$(mktemp -d)
I=remediation/integration
C=remediation/campaign
python3 "$C/build.py" --revision "$SRC" --predictor tage-sc-l --assets "$W/assets" --out "$W/build.json"
python3 "$I/regress.py" "$W" "$W/regress.json"
python3 "$I/tests/bundled_matrix.py" --work "$W" --workers 2 --evidence "$W/bundled.json.gz"
python3 "$I/tests/bundled_matrix.py" --evidence "$W/bundled.json.gz"
python3 "$C/runner.py" status "$W/bundled.json" "$W/repeat-1" --assets "$W/assets"
python3 "$C/analysis.py" --plan "$W/bundled.json" --results "$W/repeat-1" --assets "$W/assets" --out "$W/analysis"
```

The fixed 32 cells include both samples, both memory policies and eight configurations. Two independent process stores contain raw stdout, stderr and receipts. Every pair has identical report bytes across repetitions. The saved gzip bundle contains the plan, build and dependency receipts, both run receipts for every cell, and their shared raw streams. Trace and binary bytes stay in the local asset store. Exact rebuilds on different toolchains may have different digests. [Metric schema](../campaign/report-contract.md) · [Static build identity](../campaign/IDENTITY.md)

For the production adapter, warm boundary and ownership tests see the commands in the linked reports. Component tests with a clean simulator tree take the directory containing its built objects. Retain output and return codes from each procedure. Pass the actual ELF to standalone legacy CLI fixtures.

```bash
mkdir "$W/source"
git archive "$SRC" cbp2025 | tar -x -C "$W/source"
make -C "$W/source/cbp2025" clean
make -C "$W/source/cbp2025" -j2 cbp
python3 "$I/tests/measurement_regression.py" "$W/source/cbp2025" --mutants --evidence "$W/measurement.json"
python3 "$I/tests/memory_mutants.py"
python3 remediation/simulator/tests/check_scheduler.py
python3 remediation/simulator/tests/check_cache.py
python3 remediation/simulator/tests/check_cache_cutoff.py
python3 remediation/simulator/tests/components.py
python3 remediation/simulator/verification/probe_handoff.py "$SRC" "$W/handoff.json.gz"
python3 "$I/tests/predictor_integration.py" "$SRC" "$W/shadow.json.gz" --memory-policy ideal_disjoint
python3 "$I/tests/native_event_window.py" "$W/build.json" "$W/assets" --evidence "$W/event-recount.json.gz"
python3 -m unittest discover -s "$C/tests" -v
/workspace/.venvs/bfetch-htcondor/bin/python -m unittest discover -s "$C/tests" -p test_condor.py -v
```

The native adapter and distinct policy witnesses include nonzero warmup, nonzero phase, correction of delayed callbacks, all three observer arms, byte-level forwarding and a deliberately missing input. Expanded HTCondor ads and standalone packet replay are separate from site execution. [Native interface](native-interface.md) · [Measurement and independent event recount](measurement.md) · [Predictor tests](predictors.md) · [Disambiguation and split-register fixtures](memory-disambiguation.md) · [Historical comparison commands](historical-comparison.md) · [Campus and offline commands](campaign.md)

## Diagnostic builds

```bash
V=remediation/simulator/verification/diagnostics.py
python3 "$V" "$SRC" asan "$W/asan.json.gz"
python3 "$V" "$SRC" perturb "$W/perturb.json.gz"
python3 "$V" "$SRC" memcheck "$W/memcheck.json.gz"
```

ASan and UBSan run the entire INT sample with two predictor/resource settings. Memcheck with origin tracking and three allocator fills use a 10,000-instruction FP prefix. On the supplied host, the Memcheck-only loader, its debug symbols and Valgrind were extracted into private scratch from the three SHA-verified Debian packages in the original audit. Set VALGRIND, VALGRIND_LIB, AUDIT_LOADER and AUDIT_LIBRARY_PATH as documented there. Ordinary binaries and heap-fill controls use the host runtime. The native decoder also has a separately checked warning-clean and Memcheck build. [Private runtime paths and hashes](../../audit/predictors/README.md) · [Sanitizer flags](../simulator/verification/README.md)

## Figure inspection

The two Mermaid sources describe the primary model and probe lifecycle. Copy the existing renderer next to its documented Node dependencies, then run `python3 remediation/integration/figures/render.py /absolute/path/to/render.mjs`. The color pass makes the SVGs readable in static SVG viewers. The predictor figure reads actual callback records and the memory timing figure reads directed AGEN and byte-source events. Compare the older and younger branch publication at 223 and 439, and the disjoint load's issue at 10 versus 15, against the respective source records. [Renderer setup](../../docs/retry/diagrams/) · [Predictor timing](figures/predictor-timing.svg) · [Memory timing](figures/memory-timing.png)

## Release receipts

The exact release passed all 17 cross-component invocations, including the original missing-file failure, branch-policy rejection and reintroduced predictor/B-Fetch errors. The campaign and profile suite passed 51 tests, including real HTCondor Python bindings. The full native analysis validated 32 runs and emitted 60 paired treatment/control rows for this two-sample validation population. [Cross-component transcript](evidence/release-regressions.json.gz) · [Campaign tests and compiler log](evidence/release-toolchain-and-campaign.json.gz) · [Tables and analysis provenance](evidence/release-analysis.json.gz) · [Native repeat acquisitions](evidence/release-bundled.json.gz)

The full `-Wall -Wextra -Wpedantic` build succeeded with 89 warnings. Of these, 84 were unused hook parameters, four were the same aggregate initialization of the default-empty optional walk history in different translation units, and one concerned an ignored function attribute in the RAII deleter type for FILE. The release ASan/UBSan and origin-tracking runs are separate builds of the same source. Their logs identify the actual binaries and flags.
