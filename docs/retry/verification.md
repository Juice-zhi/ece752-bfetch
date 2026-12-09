# Trace verification and reproduction

## Reference, fixtures and comparisons

The reference is the simulator in `1700180f864a2bc9a36183a3c2252bf6605d7f79`, including the preliminary global blocked-candidate experiment. The **disabled** configuration represents the paper's original confidence gate. We saved the native executable before editing. An independent build in a fresh `git archive` of this revision produced the same SHA-256. The checkout had earlier documentation and tooling edits, with zero simulator-source differences. The build manifest records initial status, exact compiler and runtime packages, source hashes and binary hashes. [Build manifest](../../results/retry_sample/build.json)

All runs in this report use the two bundled **real CBP2025 sample traces**, 997,301 integer instructions and 997,741 floating-point instructions respectively. Each run is one new process over the entire input. The flags set perfect core branch prediction, disable stride, and select the named B-Fetch lookahead. The BrTC has 4,096 entries, the MHT 2,048 and the width is four. Filter counters, threshold, register availability and predictor defaults follow the binary's report. No seed is supplied. The retry mechanism uses no random number generator. [Collector and assertions](../../scripts/check_retry_traces.py)

Each gzip JSONL archive starts with a manifest containing invocation, working directory, checkout revision and status, build identity, binary SHA-256, compressed input SHA-256, and host metadata. Every subsequent line contains the configuration tuple (trace, mode, interval, bandwidth), invocation number, exact argv, exit code, full stdout and stderr. `null` denotes the omitted interval. Bandwidth zero in the tuple means the default unlimited setting. Collection requires successful process exit, the expected retired instruction count, and the expected effective interval. Select an individual report with this standard-library command, replacing the archive and zero-based row index as needed:

```bash
python3 - results/retry_sample/native-reference.jsonl.gz 0 <<'PY'
import gzip, json, sys
with gzip.open(sys.argv[1], 'rt') as f:
    manifest = json.loads(next(f))
    row = [json.loads(line) for line in f][int(sys.argv[2])]
print(row['argv'])
print(row['stdout'], end='')
print(row['stderr'], end='', file=sys.stderr)
PY
```

## Commands for the bundled traces

From the project root on a Linux x86-64 build host with the [development prerequisites](../development.md), use fresh output directories:

```bash
set -euo pipefail
out=$(mktemp -d)
ref=$(mktemp -d)
git archive 1700180 cbp2025 | tar -x -C "$ref"
make -C "$ref/cbp2025" -j4 cbp
make -C cbp2025 -B -j4 cbp
python3 scripts/check_retry_traces.py collect tage "$ref/cbp2025/cbp" \
  "$out/reference.jsonl.gz" --jobs 3 --build 'git archive 1700180, make -j4 cbp'
python3 scripts/check_retry_traces.py collect tage cbp2025/cbp \
  "$out/revised.jsonl.gz" --jobs 3 --repeats 2 --build 'current source, make -B -j4 cbp'
python3 scripts/check_retry_traces.py compare "$out/reference.jsonl.gz" "$out/revised.jsonl.gz"
python3 scripts/check_retry_traces.py summarize "$out/revised.jsonl.gz" > "$out/revised.csv"
python3 scripts/check_retry_traces.py collect runlts bin/cbp_runlts_v5 \
  "$out/frozen.jsonl.gz" --repeats 2 --build 'frozen RUNLTS v5 from 1700180'
python3 scripts/check_sample_regression.py
```

The native matrix covers both traces, all three source-build modes (oracle, tournament and core/TAGE-SC-L) and periods 0 and 64. Four extra configurations exercise the omitted interval, FP tournament with non-power-of-two interval 7, and INT oracle with finite memory bandwidth (`-W 20`) at both 0 and 64. The narrower bandwidth charges one slot per **last-level cache block** (128 bytes in these logs). It delays requests and does not reject them. The default regression also checks the ordinary INT simulator, FP TAGE B-Fetch, and FP frozen RUNLTS without B-Fetch. [Existing regression output](../../results/retry_sample/previous-regression.log)

`compare` requires identical complete historical stdout after removing the newly introduced `Retry ` lines and checks stderr unchanged. This compares the original confidence, prefetch/cache, branch and pipeline counters, configuration, instruction count, cycles, IPC and interval reports. Each pair of revised reports must match **including** instrumentation. The omitted interval and explicit zero must produce identical results. The checker requires all new counters to parse and checks phase, queue, fill, recovery and memory-traffic conservation. EOF can leave queued requests, unconsumed fills and undelivered feedback. Those residuals cannot receive an inferred useless outcome. [Metric definitions](metrics.md)

## Observed native results

**Pass.** All 16 reference configurations completed. All 32 revised runs agreed with their matched reference on every pre-existing output line and with their revised repeat on every output line. Eight configurations used the disabled interval (including omitted and explicit zero on INT oracle). All checks on the parsed retry counters passed. Three existing regression cases also passed twice. [Comparison output](../../results/retry_sample/comparison.txt) · [Reference logs](../../results/retry_sample/native-reference.jsonl.gz) · [Revised logs](../../results/retry_sample/native-revised.jsonl.gz)

The table uses the first revised run of each enabled configuration. The repeat was identical. Each delta subtracts the value in the explicit period-zero run with the same trace, predictor, width and bandwidth. Negative cycle deltas indicate faster execution. Eligible and issued count probe candidates and actual probe requests at L1 respectively. Recovered counts distinct PCs reopened by a useful probe. Every recovered PC shown here subsequently passed the ordinary gate.

| Sample | Lookahead | N | Cycles per LLC transfer | Eligible | Issued probes | Useful | Unused eviction | Recovered PCs | Net B-Fetch issues | Cycle delta |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| FP | Oracle | 64 | Unlimited | 352 | 335 | 0 | 0 | 0 | +556 | 0 |
| FP | Tournament | 64 | Unlimited | 327 | 309 | 0 | 0 | 0 | +590 | 0 |
| FP | TAGE-SC-L | 64 | Unlimited | 391 | 330 | 0 | 0 | 0 | −147 | 0 |
| INT | Oracle | 64 | Unlimited | 4,570 | 3,560 | 3 | 607 | 3 | +1,286 | −865 |
| INT | Tournament | 64 | Unlimited | 1,320 | 1,059 | 2 | 90 | 2 | −2,037 | +211 |
| INT | TAGE-SC-L | 64 | Unlimited | 1,469 | 1,175 | 1 | 88 | 1 | +2,791 | −119 |
| FP | Tournament | 7 | Unlimited | 3,360 | 2,097 | 0 | 0 | 0 | +4,108 | 0 |
| INT | Oracle | 64 | 20 | 4,666 | 3,645 | 6 | 594 | 3 | +4,940 | −400 |

For INT oracle at 64 with unlimited bandwidth, 292,537 blocked candidates yield ⌊292,537/64⌋ = 4,570 eligible probes. Of the 3,560 issued, 2,418 were redundant L1 hits, three received useful feedback, 607 received useless feedback and 532 had neither hit nor resolved feedback by the reporting boundary. Eligible probes generated 806 memory requests. At the 20-cycle bandwidth setting, direct probe-origin LLC misses generated 839 transfers and accumulated 19,949 cycles of reservation delay. This counter measures waiting at memory. An LDST putback counts a different event and can recur for the same probe. No assumption of uniform time saved per recovered load enters the deltas. The FP cases, INT tournament slowdown, and difference between direct and net traffic limit what these two traces establish about benefit.

## RUNLTS and outstanding CAE checks

The checkout supplies the frozen v5 executable and lacks the project-modified predictor sources needed to link a revised `cbp_runlts`. Eight **legacy** real-trace runs completed. Three of the four same-configuration repeat pairs yielded different complete reports. For FP at 64, both runs took 156,580 cycles. Conditional mispredictions were 1,106 and 1,080 and B-Fetch issues were 19,066 and 23,935. FP at zero and INT at zero also varied. The INT pair at 64 matched in these two launches. The frozen results establish compatibility of the earlier interval setting and expose pre-existing variability. They cannot establish deterministic execution of the project RUNLTS predictor, validate revised instrumentation on RUNLTS, or identify the variability's cause. [Frozen raw reports](../../results/retry_sample/frozen-runlts.jsonl.gz)

On CAE, obtain the team's **modified** RUNLTS source tree supporting the read-only lookahead interface. Use an authorized Linux x86-64 build/compute allocation and set `RUNLTS_SRC` to its absolute path. In the same shell as the reproduction commands above, create isolated copies and build both versions against that identical predictor:

```bash
: "${RUNLTS_SRC:?set to the team-modified predictors/runlts directory}"
test -s "$RUNLTS_SRC/cond_branch_predictor_interface.cc"
cand=$(mktemp -d)
cp -a cbp2025 "$cand/"
for tree in "$ref/cbp2025" "$cand/cbp2025"; do
  mkdir -p "$tree/predictors/runlts"
  cp -a "$RUNLTS_SRC/." "$tree/predictors/runlts/"
  make -C "$tree" -B -j4 cbp_runlts
done
(cd "$RUNLTS_SRC" && find . -type f \( -name '*.h' -o -name '*.cc' \) -print0 | \
  sort -z | xargs -0 sha256sum) > "$out/runlts-sources.sha256"
python3 scripts/check_retry_traces.py collect runlts "$ref/cbp2025/cbp_runlts" \
  "$out/runlts-reference.jsonl.gz" --repeats 2 --build '1700180 + team sources listed in runlts-sources.sha256'
python3 scripts/check_retry_traces.py collect runlts "$cand/cbp2025/cbp_runlts" \
  "$out/runlts-revised.jsonl.gz" --repeats 2 --build 'revised tree + same team sources'
python3 scripts/check_retry_traces.py compare "$out/runlts-reference.jsonl.gz" "$out/runlts-revised.jsonl.gz"
```

Preserve divergences and compare each pair's full logs. An unstable reference prevents a claim of exact equivalence. Use the [historical cohort protocol](history.md) separately for the preliminary result, and the [synthetic checks](synthetic.md) for directed resource and feedback cases.

## Final audit

The final source review traced the grant from candidate generation to queue issue and from L1 metadata to feedback. It checked the grant's dependence on blocked candidate order, ownership across replacement and redundancy, PC-zero handling, and sharing of the existing lane and bandwidth schedulers. No retry decision consults a truth-address comparison, a future branch record, a distinct-PC measurement set or an outcome counter. The hardware and diagram reviews also identified the baseline's host-order feedback timing approximation. [Hardware audit](hardware.md) · [Diagram verification](diagrams/README.md)

After the PC-zero correction, the final audit repeated the synthetic suite and CLI boundary checks and compared the archived revised output against the reference again:

```bash
python3 tests/check_retry.py
python3 tests/check_retry_cli.py
python3 scripts/check_retry_traces.py compare \
  results/retry_sample/native-reference.jsonl.gz results/retry_sample/native-revised.jsonl.gz
python3 scripts/retry_archive.py
```

The synthetic comparisons, six CLI cases, 32 revised-run checks and archival reconstruction passed. The six simulator-source digests and the executable digest matched the build manifest after the documentation edits. Existing tracked research outputs had no diff against the reference. Original training-trace replay, revised RUNLTS validation, and physical hardware validation remain open as described above. [CLI evidence](decisions.md#runtime-interval-boundary-check)
