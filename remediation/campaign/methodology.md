# Predeclared evaluation of periodic retry

The integrated v2 contract, approval procedure, operating commands and protocol amendments are in [Task 4](../integration/campaign.md). Run the historical v1 reproductions in this report from the [immutable Task 3C revision](https://github.com/Aidan-Liaw/ece752-bfetch/tree/cf91cf582542281e1ce7fb59e78f830dd9eda29c).

**Question.** On the 105 CBP2025 public training traces, how does admitting every 64th blocked B-Fetch candidate change simulated IPC relative to disabling retry on the same machine model? One paired observation comprises two executions on the same compressed trace, with the same binary, predictor, initial state, measurement boundaries and architectural settings. At the audit checkpoint, causality, lane scheduling and predictor defects prevent an architectural estimate.

## Population and units

Freeze the 105 relative input names, categories, expected retired macroinstruction counts and compressed lengths from the checked-in CBP2025 reference CSV. Its SHA-256 and the sixteen historical replication names are fixed in the cohort module. Verify a separately acquired, trusted name-to-SHA-256 inventory against the campus files before planning. Freeze that inventory, its source and the plan ID before execution. Size and decoded instruction count add independent checks. They cannot establish which compressed bytes generated the archived results. [Upstream roster](../../cbp2025/reference_results_training_set.csv) · [Cohort definition](cohort.py)

The primary population is an enumeration of the training set. Each trace carries weight 1/105. A duplicate byte stream, missing input, inconsistent count or incomplete run invalidates the affected campaign summary. Record the IDs, cause and coverage of outstanding jobs and retry under the original manifest. A changed binary or correction requires a new plan and fresh controls. Every reported cohort must contain every declared member. Keep repeats of a deterministic invocation as checks on reproducibility. They add no trace-level observations. Do not extrapolate training-set effects to deployed programs without a separately justified sampling and weighting model.

The selected-16 view replicates the identities with dedicated historical period-zero controls. The historical enabled-oracle/no-prefetch gains identified this set. Its membership stays fixed even if all fresh effects reverse. Report the other 89 as a disjoint complement and the 105 as the primary population. Derive all three views from one set of run IDs where possible. Separate selected-only or complement-only plans have their own declared denominators. The nested views of a full campaign share observations. A selected-only run cannot satisfy the full-population protocol. [Independent archive reconstruction and limits](../../audit/method/README.md)

## Conditions fixed before evaluation

| Block emitted by protocol.py | Change from primary, one setting per comparison | Scientific purpose |
|---|---|---|
| primary | Default audit geometry, perfect core conditional prediction, memory bandwidth unlimited, cold reset, full trace | Isolate retry's prefetch effect from changes in core misprediction penalty. Oracle provides a lookahead upper-bound experiment. |
| bandwidth | 10 or 20 cycles per LLC block transferred, independently | Reassess paired effects and net bytes under constrained memory service. Each block at the default LLC is 128 B. Record actual geometry and wait cycles. |
| width | Four LDST lanes or fetch width eight, separately | Check shared issue contention and dependence on fetch throughput. |
| core | TAGE-SC-L core branch prediction | Include realistic fetch misprediction pressure after the core predictor's own validation. |
| window | Skip exactly floor(N/2) macroinstructions for metrics, retain warmed machine state until EOF | Check sensitivity to reset and startup. The archived final-epoch aggregation can have different boundaries. |
| sampler | Add periods 16 and 256 at phase zero, and period 64 at initial phases 16, 32 and 48 | Bracket the primary period by factors of four and perturb which blocked candidates receive service. |

The default primary core has 1024 window entries, fetch width 16, eight LDST and sixteen ALU lanes. B-Fetch uses BRTC 4096, MHT 2048 and lookahead width four. Freeze all effective cache geometry, latencies, branch, memory-service, predictor, filter and execution controls in each run manifest. Use stride-only and no-prefetch controls for each shared machine setting and corrected binary. B-Fetch cells use stride off. Within each available lookahead predictor, compare period 64, phase zero to period zero on the same executable. Provide practical contrasts against stride and no prefetch for each enabled and disabled B-Fetch condition. An oracle result cannot establish the benefit of a realizable predictor.

Plan all four lookahead families individually. TAGE-SC-L is the prespecified primary realistic lookahead comparison. Report oracle, tournament and RUNLTS as separately labeled comparisons. The effective `compiled_core_family` names the linked predictor even in perfect timing mode. The checkpoint still calls the core predictor, updates its history and records its mispredictions under that mode. Require validation of the linked core independently of which lookahead families qualify. For oracle and tournament use the prespecified TAGE-SC-L core build. The RUNLTS lookahead uses a separately linked RUNLTS core and same-build controls. Record unavailable predictors, skipped blocks, reasons and unresolved validation evidence before examining outcomes. The primary TAGE estimand remains unavailable if TAGE is blocked. RUNLTS requires the team's modified source and a verified initialized build. TAGE requires state/RNG isolation under shadow controls. Tournament and oracle still require the shared timing, configuration and measurement gates. Different predictor executables require separate, locally matched controls and comparisons. Do not pool predictor rows into a single effect.

Use the deterministic reset and seed policy from the manifest (requested seed 0 by default). Re-execute controls on the same build to detect state leakage or nondeterminism, including variation in complete reports. A repeat discrepancy suspends the affected cell. For a stochastic successor, predeclare seed generation, seed counts and nesting within trace in a new protocol and schema before collecting evaluation data.

**Tuning.** Use synthetic or bundled development inputs for implementation, transport, and correctness. Choose architectural knobs on disjoint development inputs. Freeze the values above, software, gating evidence, cohort inventory and intended blocks before reading corrected-model training results. The sampler block is a fixed sensitivity design. Do not choose its best period or phase as the primary effect. A later tuned design evaluated on these traces must be labeled exploratory until evaluated on independent workloads.

## Measurement and estimands

Let N be the trace's independently expected retired macroinstruction count. For primary runs, count instructions and events from reset to clean EOF over [0, N). Cycles are elapsed modeled cycles between those two report boundaries. For the half-window sensitivity, use [floor(N/2), N), with both cycle boundaries, event attribution and beginning/end queue balances recorded. Use each complete interval's retired instructions divided by its integer cycle count. The exact IPC ratio of treatment to baseline on a matched interval is baseline cycles / treatment cycles.

For each predictor, shared setting and named cohort, the primary effect is exp(mean(log(p64 IPC / p0 IPC))). Report ratios or 100 × (ratio − 1) percent changes with direction. Report every paired row, median ratio, exact count below 0.99, and baseline/treatment cycles. The pooled-cycles ratio estimates the speedup of running each input once serially. The equal-category geometric mean first takes an equal-trace mean log ratio within each represented workload category, then gives each category equal weight. These denominator choices answer distinct questions. Descriptive finite-population summaries do not require inferential confidence intervals. Publish all prespecified blocks and negative effects alongside any positive result.

Report per-run and paired context for L1 requests, LLC fills/read bytes, memory wait cycles, shared LDST denials, retry opportunities/issue, redundant/useful/unused and unresolved work at the measurement boundaries. Report both arms' absolute counts and net treatment-minus-control traffic. Useful means first modeled demand touch according to the contracted definition. It does not establish cycles saved or load data consumed. Distinguish tagged direct traffic from net traffic (which includes interactions with ordinary requests). The memory byte metric covers modeled reads. Compare bandwidth waits and transfers alongside IPC when interpreting contention. [Metric definitions and checks](report-contract.md)

## Prepare the cells

Run these from the repository root. Install matplotlib 3.10.8 for the tested renderer. The first command emits a config list without invoking a simulator. Use one array per build and list only approved predictor implementations in that build. Record omitted predictors as blocked. Build, inventory, plan and campus execution commands are in the campaign and deployment guides.

```bash
set -eu
c=remediation/campaign
d=$(mktemp -d)
python3 "$c/protocol.py" primary --predictors oracle tournament tage-sc-l > "$d/primary.json"
python3 "$c/protocol.py" bandwidth --predictors tage-sc-l > "$d/bandwidth.json"
python3 "$c/protocol.py" width --predictors tage-sc-l > "$d/width.json"
python3 "$c/protocol.py" core --predictors tage-sc-l > "$d/core.json"
python3 "$c/protocol.py" window --predictors tage-sc-l > "$d/window.json"
python3 "$c/protocol.py" sampler --predictors tage-sc-l > "$d/sampler.json"
```

Primary uses all available predictors. Secondary blocks run on TAGE-SC-L as predeclared. The RUNLTS primary comparison requires a separate corrected RUNLTS build and its own none/stride controls. A gated family that shares a build can share identical control run IDs. One primary config list on one build with k lookahead families contains 2 + 2k conditions per trace. The analysis requires matched denominators independently for every trace. No execution order or availability of a scheduler slot enters the estimand.

## Derive tables and figures

After retrieval, set PLAN to the frozen plan, ASSETS to its content-addressed assets, RESULTS to its collected result root and REGISTERED_ID to the independent preregistration copy of the campaign ID. Each architectural analysis checks that registration directly before opening the run evidence. Each output directory must be new. The controlled demonstration uses the same command. Its purpose field identifies transport measurements with synthetic counters.

```bash
set -eu
c=remediation/campaign
out=$(mktemp -d)
export MPLCONFIGDIR="$out/mpl-cache" XDG_CACHE_HOME="$out/cache"
python3 "$c/analysis.py" --plan "$PLAN" --assets "$ASSETS" --results "$RESULTS" --out "$out/first" --expect-id "$REGISTERED_ID"
python3 "$c/analysis.py" --plan "$PLAN" --assets "$ASSETS" --results "$RESULTS" --out "$out/second" --expect-id "$REGISTERED_ID"
diff -qr "$out/first" "$out/second"
```

`runs.csv` binds every measured counter to its raw attempt directory, both stream hashes, trace and binary digests, source revision and run ID. The copied `plan.json` resolves exact effective parameters, full build identity and argv. `pairs.csv` names both run IDs and gives exact cycle denominators. `summary.csv` supplies named comparison and cohort totals. `settings.json` resolves the setting key shared by the CSVs and figure filenames. Each SVG gives the empirical cumulative distribution for a specific comparison in the plan's population, with a zero-change reference. Full-population figures also overlay the fixed 16 and 89 strata. `provenance.json` hashes every derived artifact, plan and analysis source and identifies the renderer and interpreter. Preserve the raw run/asset stores with that bundle. File reproducibility assumes identical accepted input attempts, code, Python, matplotlib and fonts.

## Presentation summary

1. Start with the population and the matched p64/p0 question. Show the full 105 and the two fixed strata with their denominators.
2. Label every plot by predictor, build, machine setting, period, phase and measurement window. Show the trace distribution and largest regressions alongside the geometric mean.
3. Compare absolute traffic, queueing and unresolved outcomes with stride and no-prefetch. Separate oracle opportunity from practical predictor behavior.
4. Mark each series as fresh corrected-model evaluation, transport fixture or reconstructed archive. List blocked families and campus gates. A historical headline has no role in the acceptance criteria.
