# Reconstructing the status-report result

The archived oracle runs reproduce the rounded gain from **4% with probing disabled to 23% with a global one-in-64 retry**, on a subset selected for its retry-enabled performance. The same calculation over all 105 training traces gives **0.81% and 2.60%**. These numbers come from reanalyzing recorded simulations. The corpus was absent from the cloud checkout. [Project status report](../status_report.json) · [Original design note, item 7](../bfetch_design.md) · [Per-trace evidence](archive.csv)

![On the selected 16 traces disabled and retry gains average 4.27% and 22.75%. Across all 105 these gains average 0.81% and 2.60%. Points are sorted by retry-enabled gain.](archive.png)

## Denominator, selection and aggregation

For trace *t*, divide the oracle B-Fetch IPC by the **same trace's** round-1 no-prefetch IPC. The oracle drives B-Fetch along the true path. The simulated core uses perfect branch prediction in all three runs, including the denominator. Use the simulator's reported full-run IPC to four decimal places, as in the project's summary scripts. Report percentage gain over no prefetching as `100 × (exp(mean(log(IPC_oracle / IPC_nopf))) − 1)`, with one equal weight per trace. The first and second columns below use the same trace set and denominator.

| Traces | Disabled gain | One-in-64 gain | Difference, percentage points | Paired one-in-64 / disabled IPC gain |
|---|---:|---:|---:|---:|
| Selected 16 | +4.2665% | +22.7497% | +18.4832 | +17.7269% |
| All 105 | +0.8142% | +2.6049% | +1.7907 | +1.7762% |

The files in `results/noprobe_test/` identify the sixteen disabled runs directly. Their stems exactly match the highest sixteen retry-enabled oracle IPC ratios in v2. The sixteenth, `fp_4`, gains 5.5833%. The seventeenth, `int_21`, gains 4.9613%. A 5% cutoff gives exactly the same membership here. The original command or notebook that chose these traces is absent, so rank and cutoff are observationally indistinguishable. The design note identifies the top v2 gains and specifies the geometric mean. By comparison, arithmetic means for these sixteen are +4.4083% and +27.3421%. Using the five-trace v5 focus set or the 45-trace headroom set would answer a different question. [Trace IDs in rank order](archive.csv) · [Project summary implementation](../../scripts/main_summary.py)

Selection on the treatment outcome favors workloads helped by retry. Among all 105 traces, 25 ran more than 1% slower than no prefetching with one-in-64. The largest regression was `infra_2` at −23.3034%. With probing disabled, zero crossed that slowdown threshold. Consequently, the sixteen-trace comparison documents an opportunity on responsive workloads. The full set documents heterogeneity and limits any general-performance claim.

## Runs and controls

| Input to reconstruction | Raw output under `results/` | Identity and settings |
|---|---|---|
| Denominator, 105 | `round1/nopf/<category>/<stem>.log` | Round-1 command `cbp -b -N <trace>`, no stride, no B-Fetch, zero L1 prefetch accesses |
| Enabled, 105 | `main_v2/bf_oracle/<category>/<stem>.log` | Frozen `bin/cbp_v2 -b -N -B oracle -K brtc=4096,mht=2048,width=4,probe=64 <trace>` per main driver and README |
| Disabled, selected 16 | `noprobe_test/<stem>.log` | Direct disabled comparator cited in design note. Logs print oracle, period 0 and the same filter and table parameters. Original command and executable identity are unavailable. |
| Disabled, 105 | `main_v5/bf_oracle/<category>/<stem>.log` | Frozen `bin/cbp_v5` in main driver, oracle with period 0 and `shadow=1` per README. On the sixteen shared traces, disabled cycle counts and IPC match the dedicated disabled logs. |

Each tag has a different build history. The disabled comparator's producer did not record a binary digest. The v5 oracle additionally scored shadow TAGE branches. Twelve of the sixteen disabled traces have different fetch-time conditional misprediction counts between the dedicated disabled and v5 logs, despite identical simulated cycle counts. The perfect core ignores those fetch mispredictions for timing. The archive cannot isolate shadow scoring from other binary differences. A same-build, no-shadow rerun would remove those ambiguities. The archive is sufficient to replicate the reported arithmetic, with weaker control for a causal estimate. The ten-trace `results/filter/p64` side sweep and the v1 period-16 runs are separate experiments. [Main driver](../../scripts/run_main.sh) · [Round-1 driver](../../scripts/run_round1.sh) · [Side sweep](../../scripts/run_filter.sh)

The reconstruction checks every oracle header for a confidence threshold of 0.75, maximum depth 32, BrTC 4096, MHT 2048, width four, enabled filter with initial counter 2 and threshold 3, specified probe period, stride disabled, perfect core branch prediction and unlimited main-memory bandwidth. The command supplies no seed and the retry policy uses a periodic count. Historical process seeds and host details were not recorded. The round-1, enabled and disabled instruction counts agree per trace. Names and instruction counts identify traces in the archive. Original compressed bytes or checksums would be needed to establish bitwise input identity. [Recorded configurations](../../results/main_v2/bf_oracle)

In every one of the 105 v2 oracle logs, the historical “Candidates let through as filter probes” equals `floor((filtered + let_through) / 64)`. Here `filtered` counts the blocked candidates rejected at the original confidence gate. This checks global blocked-candidate counting; it does not identify a per-PC retry rate or prove each eligible request issued. Summing full-run B-Fetch “Prefetches issued” across the sixteen traces gives **2,595,693** disabled and **9,617,285** enabled. The difference is **7,021,592** additional L1 requests over those executions. Across all 105 runs the corresponding totals are **17,361,654** and **52,320,246**. These are unweighted traffic totals and include ordinary requests from changed filter histories and altered execution timing. The historical logs do not label final usefulness or evictions by probe origin. They cannot assign all additional traffic to probe-tagged requests or establish how many PCs recovered.

## Provenance and archive check

All source logs and the report were already tracked at input revision `1700180f864a2bc9a36183a3c2252bf6605d7f79`. The initial import `9dd961f14ff42f6145f684d0d5489df379c98d49` already contained the runs. The available history has no separate simulation-time revision for these batches. The archive tree IDs below identify the exact recorded inputs independently of subsequent working-tree edits.

| Git tree | Object ID |
|---|---|
| `results/round1/nopf` | `aba746d9c16db7f1f841fd06e6b911fef1bba89a` |
| `results/main_v2/bf_oracle` | `f60a247193ffb11f057d42fa83f66c492810e323` |
| `results/noprobe_test` | `6d3aa4ea1461736aa296af29a7f6e55de8f9a41d` |
| `results/main_v5/bf_oracle` | `1f28a2f74957cf9021630ee75cc97e9199610e1b` |

The checked-in v2 binary's SHA-256 is `178d7f8b34c11c5665c3b44a3e1d2ffc26afaa72103de72863b4ba1ca04d4ffe`. For v5 it is `f0a6ee53bbdf68d572dc2b714d9c4084e1265d81d746e97fa6de8a03c7092f8e`. File identity alone does not authenticate which executable ran in an old job. The checkout already had local development guide, README and sample-tool changes. The analysis used the tracked result trees and `parse_logs.parse`. Its script, evidence table, figure and this note are new working-tree artifacts. The reanalysis ran on x86-64 Debian 13, Python 3.12.14, matplotlib 3.10.8. There is no random sampling or simulation in this command.

From the repository root, run:

```bash
git diff --exit-code 1700180 -- results/round1/nopf results/main_v2/bf_oracle results/noprobe_test results/main_v5/bf_oracle
check=$(mktemp -d)
XDG_CACHE_HOME="$check/cache" MPLCONFIGDIR="$check/mpl" MPLBACKEND=Agg \
  python3 scripts/retry_archive.py --csv "$check/archive.csv" --figure "$check/archive.png"
cmp "$check/archive.csv" docs/retry/archive.csv
```

The script checks input membership, parameters and counts, then produces the table and figure. Running it a second time reproduced the CSV and PNG byte-for-byte on the tested environment. Fonts and renderer versions can change PNG bytes. For numerical reproduction alone use `python3 scripts/retry_archive.py`. [Analysis and figure source](../../scripts/retry_archive.py)

## Pending CAE check on the original cohort

The command sequence below records the historical proposal. Fresh campus replication now uses a pinned selected-16 plan and verified receipts. The loose-log comparison entry point rejects new inputs. [Protocol and commands](../../remediation/campaign/methodology.md)

These commands are for an authorized x86-64 Linux compute allocation with the original corpus mounted. They run exactly three configurations on each of the archived sixteen traces. They were not executed against training traces in Cloud. The CPU runs are sequential, and a fresh result directory keeps prior runs intact. A single `cbp` build drives both oracle cases and the no-prefetch denominator. Keep the trace layout `<category>/<stem>.gz`. Set `TRACE_ROOT` to its absolute directory and `RESULT_ROOT` to a writable, persistent results directory before running. Start in the repository root with the reviewed extension present.

```bash
set -euo pipefail
: "${TRACE_ROOT:?set TRACE_ROOT to the existing trace directory}"
: "${RESULT_ROOT:?set RESULT_ROOT to a writable output directory}"
mkdir -p "$RESULT_ROOT"
out=$(mktemp -d "$RESULT_ROOT/oracle-retry16.XXXXXXXX")
git rev-parse HEAD > "$out/revision.txt"
git status --short --branch > "$out/status.txt"
git diff --binary HEAD -- cbp2025 > "$out/tracked-source.patch"
tar --exclude='*.o' --exclude='*.a' --exclude='*.gz' --exclude='cbp2025/cbp' \
    --exclude='cbp2025/cbp_runlts' -czf "$out/simulator-source.tgz" cbp2025
{ uname -a; g++ --version; make --version; python3 --version; } > "$out/environment.txt"
(make -C cbp2025 clean && make -C cbp2025 -j4 cbp) > "$out/build.log" 2>&1
cp cbp2025/cbp "$out/cbp"
sha256sum "$out/cbp" > "$out/binary.sha256"
cp docs/retry/archive.csv "$out/selection.csv"
awk -F, '$2 == 1 {print $1}' "$out/selection.csv" > "$out/trace-list.txt"
test "$(wc -l < "$out/trace-list.txt")" -eq 16
while IFS= read -r rel; do
  trace="$TRACE_ROOT/$rel"
  sha256sum "$trace" >> "$out/traces.sha256"
  for config in nopf p0 p64; do
    args=(-b -N)
    if [[ "$config" != nopf ]]; then
      period=${config#p}
      args+=(-B oracle -K "brtc=4096,mht=2048,width=4,probe=$period")
    fi
    log="$out/$config/${rel%.gz}.log"
    mkdir -p "$(dirname "$log")"
    printf '%q ' "$out/cbp" "${args[@]}" "$trace" >> "$out/commands.txt"
    printf '> %q 2>&1\n' "$log" >> "$out/commands.txt"
    "$out/cbp" "${args[@]}" "$trace" > "$log" 2>&1
  done
done < "$out/trace-list.txt"
python3 scripts/retry_archive.py --compare-rerun "$out" > "$out/comparison.txt"
cat "$out/comparison.txt"
```

Inspect the archived and rerun IPC for each trace/configuration before interpreting the aggregates. Verify instruction counts, startup knobs, trace checksums, binary hashes and timing counters if a pair diverges. The comparison reader was exercised with paths pointing to existing raw logs for all three configurations and recovered the two archived means. That check exercises analysis code. A source-build replication on the training traces remains outstanding.
