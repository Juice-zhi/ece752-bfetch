# B-Fetch campaign engineering report

The integrated v2 contract, approval procedure, operating commands and protocol amendments are in [Task 4](../integration/campaign.md). Run the historical v1 reproductions in this report from the [immutable Task 3C revision](https://github.com/Aidan-Liaw/ece752-bfetch/tree/cf91cf582542281e1ce7fb59e78f830dd9eda29c).

**Use this framework for local orchestration and campus transport testing. Architectural performance collection is blocked.** This work starts from the immutable audit checkpoint `0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb`. The architecture build registry starts empty. A controlled Python worker decodes the real bundled traces and emits synthetic metrics to exercise the pipeline. A separate native transport control builds the audit's x86-64 simulator and compares both complete reports with fixed audit outputs. Neither measures a corrected architecture.

## Run a complete local demonstration

Use a clean Linux checkout, Python 3.10+ with zlib and matplotlib 3.10.8 for this complete demo. The execution worker alone supports Python 3.9+. Keep all generated files on a filesystem supporting POSIX advisory locks, hard links, same-directory rename and fsync. Save the campaign ID and plan checksum independently of the result directory. When returning to the trial, compare with that original declaration.

```bash
set -euo pipefail
camp=$PWD/remediation/campaign
trial=$(mktemp -d)
echo "$trial"
python3 "$camp/manifest.py" demo --assets "$trial/assets" --out "$trial/plan.json"
id=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["campaign_id"])' "$trial/plan.json")
python3 "$camp/manifest.py" check "$trial/plan.json" --expect-id "$id"
bash scripts/run_main.sh "$trial/plan.json" "$trial/raw" --assets "$trial/assets" --workers 2 --timeout 120
python3 "$camp/runner.py" status "$trial/plan.json" "$trial/raw" --assets "$trial/assets"
export MPLCONFIGDIR="$trial/mpl-cache" XDG_CACHE_HOME="$trial/cache"
python3 "$camp/analysis.py" --plan "$trial/plan.json" --assets "$trial/assets" --results "$trial/raw" --expect-id "$id" --out "$trial/derived"
```

The eight required cells use two bundled traces, a p0/p64 pair, stride and no-prefetch. Each slot supervises one single-process executable. A nonzero run, collection or status exit means the plan is unresolved. Inspect the named run and preserved stdout/stderr, then rerun the identical plan against the same raw root. Outputs with insufficient provenance belong to the historical archive.

## From input to comparison

```mermaid
flowchart LR
  Source[Clean Git source and build recipe] --> Build[Hashed executable and attestation]
  Roster[Fixed cohort and instruction counts] --> Trace[Verified compressed trace assets]
  Protocol[Requested configurations and windows] --> Plan[Sealed plan and expected run IDs]
  Build --> Plan
  Trace --> Plan
  Plan --> Local[Bounded processes on one Linux host]
  Plan --> Stage[CHTC packets grouped by build and trace]
  Stage --> Job[Independent processes in job scratch]
  Job --> Import[Group return and scheduler history]
  Local --> Raw[Isolated attempts and hashed raw streams]
  Import --> Raw
  Raw --> Validate[Verify receipts and parse one report per expected run]
  Plan --> Validate
  Validate --> Derived[Paired tables, cohort summaries and figures]
```

```mermaid
stateDiagram-v2
  [*] --> Missing
  Missing --> Incomplete: acquire lock and start attempt
  Incomplete --> Failed: exit, signal or timeout
  Incomplete --> Invalid: mismatched input or malformed report
  Incomplete --> Valid: sync streams and atomically publish receipt
  Failed --> Incomplete: retry in a fresh attempt
  Invalid --> Incomplete: retry after diagnosing inputs
  Valid --> Invalid: digest, coverage or independent return conflict
  Valid --> Valid: reverify and resume
```

A conflict between two otherwise valid independent returns is quarantined. The raw store records both digests and retains the incoming bundle for diagnosis. Campus transfer adds job/packet/terminal evidence to the scientific identity. Scheduler grouping, host and attempt IDs describe acquisition. The input bytes, build, configuration and window define the scientific run.

## Operating and research references

| Decision or operation | Reference |
|---|---|
| Freeze a build, inventory campus traces, validate a draft and record a trusted plan ID | [Identity and configuration specification](IDENTITY.md) · [Example manifests](examples/) |
| Implement the corrected simulator interface, model-side settings and exact metric boundaries | [Report contract and metric dictionary](report-contract.md) |
| Resume local runs, classify failures, audit imported results | [Failure and recovery behavior](recovery.md) |
| Select cohorts, comparisons, periods, controls, weights and sensitivity blocks before evaluation | [Predeclared protocol and presentation summary](methodology.md) |
| Pin and deploy on one CAE workstation, measure worker count and headroom | [CAE execution](deployment/cae.md) · [Resource profiling](deployment/profiling.md) |
| Stage, expand, transfer, group and collect jobs with actual scheduler history | [CHTC execution](deployment/chtc.md) |
| Verify actual native binary/trace transport on a campus worker | [One-job native smoke](native-smoke.md) |
| Reproduce the observed engineering checks and audit the retained raw evidence | [Verification and readiness](verification/README.md) |

## Integration decisions

- **Task 3A.** Provide a clean identified build implementing the run and report contract. Drive the effective map from initialized simulator state. Verify clean EOF, decoded and retired counts, exact measurement boundaries, initial and final balances, time ordering, cache ownership, lane reservations, operand readiness and finite-bandwidth accounting. Keep the failing checkpoint as a negative control. Review and hash the validation evidence for the exact build.
- **Task 3B.** Approve each compiled implementation, core mode and seed policy separately. Require repeatable startup and absence of unintended lookahead/shadow state changes. RUNLTS needs the team's modified source, defined initialization, and the same controls on both arms. Frozen binaries lack the campaign report interface. Oracle-only performance also depends on 3A.
- **Historical evidence.** Run historical reconstruction with its own tools and archive. The selected 16 have fixed membership and a separate denominator. A newly verified 16-trace replication is a fresh series. Missing historical input and executable attestations prevent substituting archived values for missing fresh cells. [Audit method](../../audit/method/README.md)
- **Campus.** Record the authorized workstation/allocation, immutable corpus inventory, runtime, quota and measured resource envelope. Validate transferred native and controlled-worker runs, terminal scheduler history, eviction/restart and returned hashes on actual facilities. Review these before a performance pilot. Pilot results and expected-job coverage precede any decision to scale.

The local/HTCondor launcher, verifier and analysis use the same approved-build registry. Enabling an architectural build requires a reviewed code change tied to the exact attestation. Dropping unapproved predictors must be recorded before observing measurements. All shared simulator/predictor sources, archived outputs and audit evidence retain the checkpoint contents.
