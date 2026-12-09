# Integrated protocol, review and campus pilot

The primary comparison is period 64 versus period zero for each eligible lookahead family, on identical executable and trace bytes. TAGE-SC-L is the primary realizable predictor. Each trace has equal weight in the 105-trace primary geometric mean. The fixed 16 and remaining 89 use the same raw rows. The treatment, denominator, goal and minimum arm counts were selected before seeing production workload results. [Task 3C estimands and stratification](../campaign/methodology.md) · [Machine-checked roster](../campaign/cohort.py)

| Scope | Selection rule and arms | Purpose |
|---|---|---|
| Local integration validation | Bundled INT and FP. For each disambiguation policy run none, stride and p0/p64 for TAGE-SC-L, tournament and oracle. 32 runs. | Check model sensitivity and native reporting. Repeats test determinism. |
| Campus transport | One grouped bundled INT p0/p64 pair; retain both outputs and independent scheduler history. | Verify transfer, runtime and matching identity against the same frozen local input. |
| Initial architectural pilot | Fixed fp/fp_0_trace.gz and int/int_0_trace.gz, index zero in each selected category. Use primary TAGE-SC-L p0/p64, none and stride. Eight runs. | Verify complete retirements, traffic, runtime, retrieval and paired coverage on training-sized work. Neither pilot aggregate nor bundled outcomes estimate the full-population effect. |
| Primary campaign | 105 traces × eight configurations on a jointly approved TAGE-linked build = 840 runs. Shared controls plus p0/p64 for TAGE-SC-L, tournament and oracle. | Estimate effects by family. Publish 105, fixed 16 and 89 by reusing rows. Approve each omitted family separately upon validation. |
| Secondary | First run conservative disambiguation with four TAGE-linked conditions. Then predeclared bandwidth, width, charged core mispredictions, warmed suffix, sampler blocks in Task 3C. | Vary one architectural condition per comparison. History and training variants are separate diagnostics. |
| Future RUNLTS | Dedicated source-identified approved executable, linked core, per-family comparisons and same-build none/stride. | Required research objective. Its approval and evidence are independent of the other three families. |

## Model and observation identity

Version 2 binds every effective knob, including these selectors, in the canonical run digest. The plan commits the exact matrix, trace and executable hashes, source revision/tree, static dependencies, effective command and review evidence. Report, plan and analysis versions are respectively `bfetch-report-v2`, `bfetch-plan-v2`, `bfetch-analysis-v2`. Receipt and transfer-envelope semantics retain their existing version. Report fields and endpoint checks are specified in the [metric dictionary](../campaign/report-contract.md).

| Selector | Primary | Other supported settings and constraints |
|---|---|---|
| memory_disambiguation | ideal_disjoint | conservative. The primary choice preserves the upstream dependence-oracle abstraction while enforcing chronological address/data availability for an actual overlap. It does not select lookahead or core prediction. |
| core_history_policy | resolved-prefix | cbp-fetch is the historical correct-path fetch-history abstraction. Allowed with none, stride, tournament or oracle; a realizable core walk or shadow must not inherit this privileged history. |
| bfetch_training_policy | retirement | resolved-prefix. Learned tables publish at their chosen ordered boundary. |
| core_branch_predictor, seed | perfect, 0 | Real tage-sc-l core enables its redirect cost. Both modes require the linked implementation's validation; the decoded conditional direction is still scored. Seed zero is the supported deterministic reset. |

`purpose=transport` names the synthetic fixture. `purpose=validation` permits a clean static TAGE-linked native build to run on the two individually SHA-256-, length- and count-pinned samples. The standalone packet worker and the full-plan validator both enforce that limit. `purpose=architecture` requires external build and per-run approval. The scientific identity persists across CAE and CHTC acquisition. A locally generated JSON report alone cannot enter production analysis. The worker accepts a strictly validated manifest, verifies staged bytes before and after execution, captures exit status and publishes an immutable attempt record.

## Candidate build and bundled validation

From a clean checkout containing the chosen full source SHA, with GNU make, a C++17 compiler, binutils, static zlib and libcrypto available. Keep scratch outside the checkout. If only some lookahead families are candidates, specify e.g. `--admit-lookahead oracle tournament` on the build command and the same families on the protocol command. This changes the attestation and keeps the independent linked-core gate. Files in the content-addressed store use their full SHA-256 as basename.

```bash
set -euo pipefail
: "${SRC:?set to the exact integrated source commit}"
C=$PWD/remediation/campaign
W=$(mktemp -d)
python3 "$C/build.py" --revision "$SRC" --predictor tage-sc-l --assets "$W/assets" --out "$W/build.json"
python3 "$C/protocol.py" primary --predictors tage-sc-l tournament oracle > "$W/primary.json"
python3 "$C/protocol.py" disambiguation --predictors tage-sc-l tournament oracle > "$W/conservative.json"
for block in primary conservative; do
  python3 "$C/manifest.py" plan --purpose validation --population samples --traces cbp2025/sample_traces \
    --configs "$W/$block.json" --build "$W/build.json" --assets "$W/assets" --out "$W/$block-plan.json"
  python3 "$C/runner.py" run "$W/$block-plan.json" "$W/$block-results" --assets "$W/assets" --workers 2 --timeout 600
  id=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["campaign_id"])' "$W/$block-plan.json")
  python3 "$C/analysis.py" --plan "$W/$block-plan.json" --assets "$W/assets" --results "$W/$block-results" \
    --expect-id "$id" --out "$W/$block-analysis"
done
```

Inspect all stdout/stderr and accepted receipts. Retain the execution commands, compiler and linker logs, binary checksum, input digests, precise warmup/start/end coordinates, comparison tables and counters. A subsequent execution of the same frozen run in an independent root must reproduce both captured streams.

## External approval and independent preregistration

The execution registry is empty on delivery. Registration is a **subsequent reviewed supervisor commit**. It leaves the previously built ELF, verified source tree and validation run IDs intact. The registry key is the canonical approved build digest. Its value is the explicit set of allowed architecture run IDs. Changing an effective policy, predictor, trace, roster cell, window, bytes, source revision or gate evidence creates a different identity. A registration for eight pilot rows cannot admit additional full-campaign rows. The supervisor, standalone packet worker and analysis validate these gates; direct invocations of a simulator are research diagnostics. The native executable implements the contract independently of the approval registry.

1. Freeze the clean candidate build and its bundled `validation` plan. Keep logs, toolchain record and candidate receipt. Run exact-binary checks and independent cross-component tests. Verify coverage and correctness first. Evidence SHA-256 values refer to actual files in the content-addressed store.
2. An accountable reviewer decides each gate independently. Each gate file contains exactly `schema="bfetch-gate-review-v1"`, `gate`, `reviewer`, `verdict="pass"`, `candidate_sha256` and a nonempty `evidence_sha256` list. The candidate digest is SHA-256 of canonical JSON of the original build with empty gate evidence. Include raw test records identifying that build and the reviewed effective configurations, mutation failures and a rationale for the decision. Use simulator, report, core:tage-sc-l and each admitted lookahead family as gate names. A missing or unsuccessful decision keeps the gate closed.
3. Bind the review documents with the command below, then freeze an architecture draft with the resulting receipt. Register the plan ID independently of the run store. Review named inputs, scope, site identity, exact options, and sealed draft. The scope tool rehashes evidence, executable and traces and emits the proposed mapping. A human reviews a supervisor-only diff registering that exact mapping in `manifest.APPROVED_BUILDS`. Issuing a scope file has no execution authority by itself.
4. Identify the supervisor commit on every backend. Keep the same pinned binary. Verify the independently recorded plan ID without `--draft` using the approved supervisor. Any rebuild requires checking the resulting build digest. A subsequent scope expansion needs its own review.

## Campus commands for the next task

Use the [CAE access, quota and scratch procedure](../campaign/deployment/cae.md), [resource profiler](../campaign/deployment/profiling.md) and [CHTC transfer, history and recovery commands](../campaign/deployment/chtc.md). The separate [historical static ELF smoke](../campaign/native-smoke.md) retains frozen expected stdout for testing transport.

For integrated transport, on the trusted build host choose the TAGE p0/p64 pair and freeze the two validation runs. Archive the plan, independently recorded ID, candidate receipt and digest-named assets. Copy the **same bytes** to campus. `TRIAL` is fresh private scratch; `ASSETS` is the verified store and contains the executable and sample. Use one process per simulation, then measure concurrency before sizing a campus job.

```bash
python3 -c 'import json; print(json.dumps([dict(prefetch="bfetch",predictor="tage-sc-l",retry_period=p) for p in (0,64)]))' > "$W/smoke-cells.json"
python3 "$C/manifest.py" plan --purpose validation --population sample-int --traces cbp2025/sample_traces \
  --configs "$W/smoke-cells.json" --build "$W/build.json" --assets "$W/assets" --out "$W/smoke-plan.json"
python3 "$C/manifest.py" check "$W/smoke-plan.json" --expect-id "$REGISTERED_SMOKE_ID"
python3 "$C/deployment/profile.py" "$W/smoke-plan.json" "$W/assets" "$TRIAL/w1" --workers 1 --timeout 600
python3 "$C/deployment/profile.py" "$W/smoke-plan.json" "$W/assets" "$TRIAL/w2" --workers 2 --timeout 600
python3 "$C/condor.py" prepare "$W/smoke-plan.json" "$W/assets" "$TRIAL/stage" --group-size 2 \
  --memory-mib "$MEM_MIB" --disk-mib "$DISK_MIB" --timeout 600
(cd "$TRIAL/stage" && condor_submit -dry-run "$TRIAL/site.ads" campaign.sub)
```

After site authorization, the following Bash function submits and collects the exact staged jobs on the assigned CHTC access point. Use the real scheduler history as the collector's completion evidence. Register the expected plan ID and the selected supervisor revision on the trusted host before transport. Record eviction/restart, returned stream hashes, resource and filesystem behavior at the intended site. This work performed no campus submission.

```bash
submit_and_collect() (
  set -euo pipefail
  plan=$1 stage=$2 results=$3 count=$4
  cd "$stage"
  test "$(wc -l < jobs.txt)" -eq "$count"
  condor_submit -dry-run site.ads campaign.sub
  condor_submit -maxjobs "$count" -terse campaign.sub > submission.txt
  cluster=$(cut -d. -f1 < submission.txt)
  [[ "$cluster" =~ ^[0-9]+$ ]]
  condor_wait -wait "$SITE_TIMEOUT" "logs/$cluster.events"
  condor_history "$cluster" -attributes ClusterId,ProcId,JobStatus,ExitBySignal,ExitCode,BfetchSubmissionId,BfetchPacket,MemoryUsage,DiskUsage,RemoteWallClockTime,BytesSent,BytesRecvd,NumJobStarts \
    -json > "logs/$cluster.history.json"
  python3 "$C/condor.py" collect "$plan" "$W/assets" "$stage" "$results"
  python3 "$C/runner.py" status "$plan" "$results" --assets "$W/assets"
)
# Future authorized transport smoke. Inputs are absolute paths.
submit_and_collect "$W/smoke-plan.json" "$TRIAL/stage" "$TRIAL/chtc-results" 1
```

After architecture and site review, on a trusted campus host bind validated code, a frozen independent 105-trace inventory, the prescribed eight pilot cells and the signed-off analytical plan. The pilot planner only stages its two selected traces. Inventory enrollment reads the already authorized campus dataset locally.

```bash
: "${CORPUS:?campus trace root}" "${INVENTORY:?frozen 105-trace JSON}" "${INVENTORY_SHA:?independently registered digest}"
echo "$INVENTORY_SHA  $INVENTORY" | sha256sum -c -
python3 "$C/review.py" bind --build "$W/build.json" --review "$W"/reviews/*.json --assets "$W/assets" --out "$W/reviewed.json"
python3 "$C/protocol.py" primary --predictors tage-sc-l > "$W/pilot-cells.json"
python3 "$C/manifest.py" plan --purpose architecture --population pilot2 --inventory "$INVENTORY" --traces "$CORPUS" \
  --configs "$W/pilot-cells.json" --build "$W/reviewed.json" --assets "$W/assets" --out "$W/pilot-plan.json"
python3 "$C/review.py" scope --plan "$W/pilot-plan.json" --expect-id "$REGISTERED_PILOT_ID" \
  --assets "$W/assets" --out "$W/pilot-scope.json"
# Use the subsequently reviewed supervisor with the pilot scope registered.
python3 "$C/manifest.py" check "$W/pilot-plan.json" --expect-id "$REGISTERED_PILOT_ID"
python3 "$C/runner.py" run "$W/pilot-plan.json" "$W/pilot-results" --assets "$W/assets" --workers "$WORKERS" --timeout "$TIMEOUT"
python3 "$C/runner.py" status "$W/pilot-plan.json" "$W/pilot-results" --assets "$W/assets"
python3 "$C/analysis.py" --plan "$W/pilot-plan.json" --expect-id "$REGISTERED_PILOT_ID" \
  --results "$W/pilot-results" --assets "$W/assets" --out "$W/pilot-analysis"
```

For the future authorized CHTC pilot, stage two sequential groups of four conditions when the resource profile supports that duration. The previous function uses absolute paths and the `SITE_TIMEOUT` chosen from site walltime and queue limits.

```bash
python3 "$C/condor.py" prepare "$W/pilot-plan.json" "$W/assets" "$TRIAL/pilot-stage" \
  --group-size 4 --memory-mib "$MEM_MIB" --disk-mib "$DISK_MIB" --timeout "$TIMEOUT"
submit_and_collect "$W/pilot-plan.json" "$TRIAL/pilot-stage" "$TRIAL/chtc-pilot" 2
python3 "$C/analysis.py" --plan "$W/pilot-plan.json" --expect-id "$REGISTERED_PILOT_ID" \
  --results "$TRIAL/chtc-pilot" --assets "$W/assets" --out "$TRIAL/chtc-pilot-analysis"
```

Compare each run's raw streams with the same frozen CAE run. Retain failed attempts and use `--resume-from` against the existing import store for the next stage. Gate full-population collection on eight complete cells, independent review of modeled events, site resources, trace availability and authorization. Produce a new reviewed scope covering exactly the primary rows.
## Observed orchestration and offline transport

The clean supervisor at `18ea249137b4b8cc0f3830dfc5168e6265ff8557` passed 50 Python tests with the actual HTCondor bindings for submit/worker tests and the profiler's child-RSS test. The controlled demonstration sealed campaign `b0754749217f09fde63c9f27af432b8698bd2f4e2c8b223074ec3c820c8da47f`. HTCondor expanded two groups, one per bundled trace. Each of the eight required cells passed local execution and standalone worker replay; the two acquisition paths produced identical stdout and stderr for each cell. The injected group failure was rejected, valid members survived import and the fresh retry recovered the missing member. Synthetic counters exercise transport, accounting faults and paired analysis. Verification evidence includes the class ads, transfer packets, termination witnesses, local and imported attempt receipts, individually hashed streams and table digests. [Offline evidence](evidence/campaign-v2-offline.tar.gz)

```bash
set -eu
d=$(mktemp -d)
echo '10b8ad72adef2151f3cf2326635291e4a2b7392288dec0a3fe54276a83bcdb86  remediation/integration/evidence/campaign-v2-offline.tar.gz' | sha256sum -c -
tar xzf remediation/integration/evidence/campaign-v2-offline.tar.gz -C "$d"
python3 remediation/campaign/verification/check_demo.py "$d/plan.json" "$d/local" "$d/imported"
cat "$d/framework.commit" "$d/condor-version.txt"
```

Use the Python test loop from [verification/reproduce.sh](../campaign/verification/reproduce.sh) to repeat the suite. Set `CONDOR_CONFIG=/dev/null` and use the HTCondor interpreter for `test_condor.py`. New local and replay attempts carry new acquisition IDs. Machine-readable reports and validated effective settings can be compared for the same frozen run ID. A live campus job adds actual site terminal evidence.

To compare the integrated native CHTC smoke with the CAE profiler's first trial, retain both original result stores and the frozen asset store. This check validates all receipts, requires distinct original worker attempts, and compares each raw stream for the independently registered plan.

```bash
python3 remediation/integration/tests/compare_acquisitions.py --plan "$W/smoke-plan.json" \
  --expect-id "$REGISTERED_SMOKE_ID" --assets "$W/assets" --first "$TRIAL/w1/results" --second "$TRIAL/chtc-results"
```

The recorded GNU linker warns about glibc runtime requirements of `dlopen`, `getaddrinfo` and `gethostbyname` in static libcrypto objects. The execution path hashes locally opened files with SHA-256 and the ELF check verifies absence of a dynamic interpreter and NEEDED entries. Keep the target-site execution and complete-report comparison in the smoke checklist.

## Integrated ELF transport result

Two clean exports of simulator commit `14b7ada58bd18cd1eb2dd4b59e6a0bf75218952a` built independently into identical static executables and identical complete receipts. The ELF SHA-256 is `d27e7e68ec72aa35677ce00a9650a1245ace626c67415f4e05a7462d1e2d8a42`. The integrated INT TAGE-SC-L p0/p64 pair retired 997,301 macroinstructions in 313,938/313,886 cycles. An independent HTCondor worker replay of the grouped pair matched both raw streams for both runs. Running the same local plan a second time reused the original attempts. The p64 arm issued 992 probes, delivered zero first-touch credits and ended with 158 untouched resident probe owners. These measurements exercise the native model on the bundled trace. The selected campus workers still require a live transfer and runtime test. [Native replay evidence](evidence/native-transport.tar.gz)

To verify the retained pair with an independently rebuilt CAS, use the same static toolchain and `build.py` settings as the build recipe. `ASSETS` should contain the digest-named sample and binary and can be the asset store from the bundled validation commands above.

```bash
set -eu
d=$(mktemp -d)
echo 'ee89241660b4d578fb6545ee4a5cbb1dc398d6a72ec5329066d729b8cf2c414e  remediation/integration/evidence/native-transport.tar.gz' | sha256sum -c -
tar xzf remediation/integration/evidence/native-transport.tar.gz -C "$d"
python3 remediation/integration/tests/compare_acquisitions.py --plan "$d/plan.json" \
  --expect-id 1080b6c538f9c43aa29345a674baf11de379f47a3914be721dd17547503e6703 \
  --assets "$ASSETS" --first "$d/local" --second "$d/imported"
```

## Release transport after the missing-file correction

Use simulator commit `87cf77515f15b5d6e60233d688e534cb81ee90fc` for the next transport smoke. Two independent clean builds produced identical receipts and ELF SHA-256 `a5892f22f6acf44c59758af98170c5c03c84fe29eb99786e59656264ca74244a`. Validation plan `a26be901842dc1358dfd11f78d5fac909df3d038677cebf0c2af2349052f3155` pins INT p0 run `59eee64f9a815d6fd990275d81a7ecb78f862c0d7219e5ebabeda2a104522e97` and p64 run `66fbaa9c336d7927c1b2712739c959072b1dcb8a3bdd6da6080906517dbd9e0a`. Both initial native attempts failed their deliberate 0.05-second timeout. Restart completed both new attempts, preserved the failed receipts and reused the successful attempts on a third launch. The independently transferred grouped worker matched both local reports and stderr at 313,938/313,886 cycles. Resealed manifests with the wrong executable length or opened trace length each exited 1 with empty stdout. Production approval remains pending. [Release transport archive](evidence/release-transport.tar.gz)

```bash
set -eu
C=$PWD/remediation/campaign
W=$(mktemp -d)
d=$(mktemp -d)
SRC=87cf77515f15b5d6e60233d688e534cb81ee90fc
REGISTERED_SMOKE_ID=a26be901842dc1358dfd11f78d5fac909df3d038677cebf0c2af2349052f3155
echo 'd7cf4bcc3db078c0a4ee91bc918bb022c9b884a7843d8af56979ae17c2b588c3  remediation/integration/evidence/release-transport.tar.gz' | sha256sum -c -
tar xzf remediation/integration/evidence/release-transport.tar.gz -C "$d"
python3 "$C/build.py" --revision "$SRC" --predictor tage-sc-l --assets "$W/assets" --out "$W/build.json"
cmp "$d/build.json" "$W/build.json"
python3 "$C/manifest.py" plan --purpose validation --population sample-int --traces cbp2025/sample_traces \
  --configs "$d/cells.json" --build "$W/build.json" --assets "$W/assets" --out "$W/smoke-plan.json"
python3 "$C/manifest.py" check "$W/smoke-plan.json" --expect-id "$REGISTERED_SMOKE_ID"
python3 remediation/integration/tests/compare_acquisitions.py --plan "$W/smoke-plan.json" \
  --expect-id "$REGISTERED_SMOKE_ID" --assets "$W/assets" --first "$d/local" --second "$d/imported"
```

Transfer this frozen `$W/smoke-plan.json` and `$W/assets` for the authorized CAE profiling and one-job CHTC commands above. Acquire fresh target-site receipts before reviewing the architecture pilot.
