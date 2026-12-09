# Verification record and readiness

The integrated v2 contract, approval procedure, operating commands and protocol amendments are in [Task 4](../../integration/campaign.md). Run the historical v1 reproductions in this report from the [immutable Task 3C revision](https://github.com/Aidan-Liaw/ece752-bfetch/tree/cf91cf582542281e1ce7fb59e78f830dd9eda29c).

The end-to-end evidence was acquired locally from clean framework commit `32991f647f793f39d5796fa03e10c15c8d2349bc`. The transport plan's campaign ID is `9064e5240d970e2cbbe48f847866b7792b97121ac4ed0c1c3d8e549ac7516f34`. The two inputs are the tracked compressed CBP samples. All fixture counters are synthetic. The two native runs use the known-defective audit simulator exclusively as byte-for-byte transport controls.

| Decision | Status and evidence required to advance |
|---|---|
| Local orchestration | **Go** on the tested Linux filesystem for bounded execution of eligible plans. Parallel processes, clean restart, both signal paths, atomic result validation and exact coverage passed. |
| CAE execution readiness | **Go for a single-workstation smoke and resource profiling.** Actual CAE session policy, mounts, locking, runtime, quota, SMT and sustainable worker count require campus measurements. |
| Offline HTCondor validation | **Go.** HTCondor 24.0.24 expanded the submission. Empty local execute directories, transferred inputs, grouped workers, return import and matching raw output passed. |
| Actual CHTC transport testing | **Go for the documented minimal campus smoke.** Live dispatch, runtime compatibility, transfer, termination history, eviction, restart and output retrieval await access to an assigned pool. |
| Architectural performance pilot | **No-go**, including oracle-only. Require the reviewed 3A model, model-derived v1 reports, and the separately validated linked core and lookahead families from 3B. |
| Full campaign | **No-go.** Require the pilot gates, frozen campus byte inventory of all training inputs, registered analysis plans and predictor availability, representative campus profiles, validated CHTC/CAE paths for the selected backends and complete paired pilot evidence. |

## Observed checks

| Check | Observed outcome and evidence |
|---|---|
| Starting tree and independent audit | The supplied clean checkout was `retry-probe` at `131fb6204a4ab1305c928ee29dc9df294fe3e66d`, with only the assigned fork as its origin. Remote `retry-probe-audit` resolved to `0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb`. The new branch started in a clean worktree with tree `7247e89d959971ed53464f96d997bbf42710fd59`. The original artifact verifier and fault-injection transcript reproduced in a separate checkout of that exact commit. [Audit transcript](../../../audit/method/check-gates.txt) |
| Automated regression suite | **46 passed**, zero skips. Analysis 4, HTCondor 5, independent integration 2, legacy entry points 6, manifest 10, strict reports 9, local runner 9, profiler 1. Individual checks appear in `tests.log` in the evidence archive. |
| Manifest and report faults | Duplicate keys, aliases, substituted same-count inputs, changed core/cache/predictor/period/phase, altered command, wrong boundaries, overflow, lost EOF, concatenation and a wrong executable were rejected. Tests mutate and reseal plan subsets, truncate 100 seeded report prefixes and exercise 256 seeded mutation draws on typed run fields. A cross-component test rejects two direct probe memory transfers from one issued probe in a cold full window. [Tests](../tests/) |
| Execution and coverage faults | PID overlap stayed within the requested bound. Concurrent drivers could not claim the same run twice. Exit 17, empty/malformed reports, timeout, signal interruption, abandoned attempts, changed receipts/streams, unexpected IDs and disagreeing valid returns prevented acceptance. Verified resume preserved successful attempts. Partial group recovery transferred only the pending run in a new stage. |
| Full transport demonstration | Two traces × four configurations gave **8/8 local** and **8/8 offline-replay** valid runs. Two ClassAds grouped the four configurations sharing each trace. An independent reader recomputed both identity levels, checked the Cartesian cell set, bundled bytes and counts, receipts, p64 positive control and exact stdout/stderr equality across both paths. Scheduler-history tests used constructed records. |
| Derived data | From the same eight accepted attempts, two independent derivations produced byte-identical outputs. The bundle records 8 run rows, 10 per-trace comparisons, 5 summary rows and the digests of 5 SVG figures. Counts exercise the analysis pipeline. The synthetic full-population test separately exercises the 105/16/89 denominators without running training traces. |
| Native transport control | A fresh static x86-64 build from the frozen audit revision hashed to `989da17cab3dad553c370a8849a28645ebde2b9b10a9a2248beadf8ec5663a1e`. Both 997,301-instruction integer processes exited zero. The p0 and p64 reports matched the audit reference in full, including 0 and 1,175 issued probes respectively. Both stderr streams were empty. The paired one-job native ad expanded offline. [Reference reports](../../../audit/method/pilot-raw/) |
| Architecture gate | The sample architecture draft using the actual audit ELF and four declared conditions per trace validated structurally. Running this plan stopped at the missing source/build/predictor evidence gate with exit 2, before creating a result store. See `architecture-draft.json` and `draft-check.txt` in the bundle. |
| Resource profiling | A separate clean-snapshot two-worker trial captured Linux resource counters and completed independent coverage. Its archived profile, limitations, reconstruction commands and actual scratch/RSS observations are in the [profiling guide](../deployment/profiling.md). |
| Historical continuity | Reconstructed `docs/retry/archive.csv` matched its committed bytes. This check reads archived logs. It gives no new architectural observations. [Historical method](../../../audit/method/README.md) |

## Verify the retained evidence

The compact archive contains the complete local and imported raw attempts, original returned receipts, group packets, offline terminal witnesses, expanded ads, native raw streams, frozen plan, tables, figure hashes and test transcript. Trace and executable bytes are reproducible from the stated sources. The archive contains no training trace bytes. Check the archive SHA, extract into an empty directory, then run the independent demo reader, full validator and renderer via the command below. Use Python 3.12.14 and matplotlib 3.10.8 to compare exact rendering and provenance bytes. [Raw evidence](local-transport.tar.gz) · [Standalone example plan](../examples/transport-plan.json)

```bash
set -euo pipefail
c=remediation/campaign
echo '3b29b2d12461c33c0f783083ccff890aaddaf7cc8d1cdfbcd4cacce2f4925ea6  remediation/campaign/verification/local-transport.tar.gz' | sha256sum -c -
received=$(mktemp -d)
tar -xzf "$c/verification/local-transport.tar.gz" -C "$received"
python3 "$c/verification/check_saved.py" "$received"
```

## Reproduce from fresh processes

Run from a clean Linux x86-64 checkout with GNU g++, make, binutils, tar, static C/C++ and zlib archives. The orchestration and parser use the Python standard library. Analysis uses matplotlib. Offline submit expansion uses the official HTCondor wheel. The cloud environment supplies its interpreter under `/workspace/.venvs/bfetch-htcondor/bin/python`. To create equivalent isolated analysis/bindings environments outside the checkout, use the following with CPython 3.12.

```bash
set -euo pipefail
d=$(mktemp -d)
python3.12 -m venv "$d/analysis-env"
"$d/analysis-env/bin/python" -m pip install 'matplotlib==3.10.8'
python3.12 -m venv "$d/condor-env"
"$d/condor-env/bin/python" -m pip install --only-binary=:all: 'htcondor==24.0.24'
PYTHON="$d/analysis-env/bin/python" CONDOR_PY="$d/condor-env/bin/python" \
  bash remediation/campaign/verification/reproduce.sh "$d/acquisition"
```

On the supplied cloud host the shorter command below uses the configured Python and bindings. It runs no scheduler client and needs neither the original corpus nor an allocation.

```bash
d=$(mktemp -d)
bash remediation/campaign/verification/reproduce.sh "$d/acquisition"
```

The reproduction script preserves the new raw store and stage. Repeated acquisitions have new attempt and submission IDs. A different checkout or planner runtime also changes the fixture build record, and hence its campaign ID. Use the saved-input check for byte-for-byte comparisons with the retained tables and figures. For the original intentionally failing audit gates, run `audit/method/check_gates.py` at the immutable audit revision. That program specifies the checkpoint's failures as its expected outputs.
