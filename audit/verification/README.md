# Build, input and regression evidence

On 2026-11-30, the supplied directory was /workspace. Its ece752-bfetch checkout had origin https://github.com/Aidan-Liaw/ece752-bfetch.git for fetch and push, branch retry-probe at 131fb6204a4ab1305c928ee29dc9df294fe3e66d, a clean tracked/untracked working tree under normal git status, and ignored build products. Its local branches were retry-probe and work. It lacked the evidence object. A fresh remote advertisement showed main, retry-probe and retry-probe-evidence at the three specified revisions, with no audit branch. We used an independent clone under /workspace/work/audit, switched from the evidence SHA to a new retry-probe-audit, and verified a clean starting tree. The original checkout supplied no build objects for the baseline or revised native builds. Independent checkout is also important for the stale-executable issue described below.

[Implementation paths](implementation-paths.tsv) and [supplementary paths](supplement-paths.tsv) come from name-status diffs between successive commits. The Git parent links, file counts and build-time hashes can be checked from any clone. When a local historical handoff was available, the provenance check also resolved its deduplicated inventory and checked the six FP sequence entries and the separate stride-on observation. This part used historical outputs. The remaining checks run without that private archive. [Checker](provenance.py) · [Observed verification](provenance.txt)

## Repeat the native regression

Run in a clean clone of the published audit branch. The commands use the two compressed samples checked into the repository. Recreating every result in the architecture appendices is optional for this build check.

```bash
set -euo pipefail
tmpdir=$(mktemp -d)
mkdir "$tmpdir/ref"
git archive 1700180f864a2bc9a36183a3c2252bf6605d7f79 cbp2025 | tar xf - -C "$tmpdir/ref"
make -C "$tmpdir/ref/cbp2025" clean
make -C "$tmpdir/ref/cbp2025" -j2 cbp
make -C cbp2025 clean
make -C cbp2025 -j2 cbp
python3 tests/check_retry.py --evidence "$tmpdir/unit.json.gz"
python3 tests/check_retry_cli.py --raw "$tmpdir/cli.jsonl.gz"
python3 scripts/check_sample_regression.py
(cd cbp2025 && python3 scripts/trace_exec_training_list.py --trace_dir sample_traces/ --results_dir "$tmpdir/upstream")
python3 scripts/check_retry_traces.py collect tage "$tmpdir/ref/cbp2025/cbp" "$tmpdir/ref.jsonl.gz" --build 'clean baseline'
python3 scripts/check_retry_traces.py collect tage cbp2025/cbp "$tmpdir/revised.jsonl.gz" --repeats 2 --build 'clean evidence source'
python3 scripts/check_retry_traces.py compare "$tmpdir/ref.jsonl.gz" "$tmpdir/revised.jsonl.gz"
python3 audit/verification/verify_matrix.py
python3 audit/verification/paired.py "$tmpdir/ref/cbp2025/cbp" cbp2025/cbp "$tmpdir/extra.json.gz"
bash audit/verification/incremental.sh
```

The last matrix verifier reads the **committed fresh records** in this folder and the earlier records under results/retry_sample. It checks unique cases, repeats, ELF and input hashes, command arguments, exit status, EOF and instruction count, one final summary, 21 retry counters, every legacy line and full repeat stdout. The collector commands above also write new records outside the checkout. An independent clean build can obtain a different ELF hash on another toolchain. Compare full reports and diagnose that difference before using the exact-hash verifier on a new environment.

[Environment](environment.txt) · [Baseline build](reference-build.log) · [Revised build](revised-build.log) · [Native matrix transcript](matrix.txt) · [Baseline raw](ref.jsonl.gz) · [Revised raw](revised.jsonl.gz) · [Synthetic component suite](component-check.txt) · [CLI](cli-check.txt) · [Sample regression](regression.txt) · [Upstream runner](upstream.csv) · [Imperfect-core controls](paired.txt)

## Incremental builds

Changing a library implementation and running make cbp recompiled its object and updated libcbp.a. The executable retained its old digest and lacked the introduced report marker. Explicit relinking made the marker visible. cbp2025/Makefile lines 44–51 and 57–61 give the archive an order-only dependency through a phony target. The listed top-level dependency cond_branch_predictor_interface.h is also absent. Use generated C++ header dependencies and a normal dependency on the library archive, and place object files before the libraries at link time. Until then, clean before comparison and hash the actual executable. [Scratch-only reproduction](incremental.sh) · [Output](incremental.txt)

## Instrumented full-trace control

A clean GCC ASan/UBSan build completed the entire INT oracle N=64 sample with 997,301 instructions, 308,240 cycles, 3,560 issued probes and three directly recovered PCs. The run exited zero without a sanitizer diagnostic. Leak checking was disabled for this test; teardown and uninitialized-state diagnostics are covered separately. A normal completed sample and sanitizer silence do not exclude the directed failures. [Full report, stderr, environment options and hashes](sanitized.json.gz) · [Summary](sanitized.txt) · [RUNLTS and TAGE diagnostics](../predictors/README.md)

```bash
set -eu
scratch=$(mktemp -d)
git archive 2e66acc cbp2025 | tar xf - -C "$scratch"
make -C "$scratch/cbp2025" -j1 OPT='-O1 -g1 -fsanitize=address,undefined -fno-omit-frame-pointer' cbp
python3 audit/verification/sanitized.py "$scratch/cbp2025/cbp" "$scratch/asan.json.gz"
```
