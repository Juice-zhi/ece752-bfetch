# Native transport control

This one-job check runs the immutable audit simulator on the bundled integer sample, once each with `probe=0` and `probe=64`. The positive arm exercises enabled prefetch feedback. A pass establishes that the designated executable and compressed trace arrived and produced both known complete reports on that host. The cache-ordering and predictor defects in this simulator still apply. The general campaign uses a different report interface and cannot import these output files.

## On a trusted x86-64 Linux build host

Use a checkout containing the audit commit, GNU make, g++, static C/C++ and zlib archives, binutils and Python 3.8+. Keep the stage outside the repository. The builder exports only the immutable source with Git, builds fresh objects, tests for a static ELF, and records tool versions, archive digests, build log hash, exact commands, input hashes and reference report hashes.

```bash
set -euo pipefail
repo=$PWD
scratch=$(mktemp -d)
stage=$scratch/native
python3 "$repo/remediation/campaign/native_smoke.py" prepare "$stage"
python3 "$repo/remediation/campaign/native_smoke.py" replay "$stage"
python3 "$repo/remediation/campaign/native_smoke.py" check "$stage" --backend local
(cd "$stage" && sha256sum smoke_manifest.json > reference.sha256)
```

Retain `reference.sha256` and a copy of the manifest on the trusted host. Copy the stage to a fresh directory on an authorized CAE workstation or CHTC access point. For CAE, copy its inputs into a new directory without the local replay outputs and run the following from the transferred stage.

```bash
set -euo pipefail
sha256sum -c reference.sha256
fresh=$(mktemp -d)
cp cbp-static sample_int_trace.gz native_smoke.py smoke_manifest.json "$fresh/"
python3 ./native_smoke.py replay "$fresh"
python3 ./native_smoke.py check "$fresh" --backend local
```

## One CHTC job, for a future campus operator

Use the site access and storage procedure in the [CHTC guide](deployment/chtc.md). The execute point needs Linux x86-64 and `python3` in PATH. Inputs and results transfer by name. The 1 CPU, 128 MiB memory and 32 MiB disk requests apply to this small, two-process **sequential** native test. Use the profiler for training-sized work. The submit file requires normal execution and output retrieval. If evicted, the short pair restarts from its first arm. Keep its event log, job stdout/stderr and all four simulator streams.

```bash
# On the assigned access point, in the copied stage.
set -euo pipefail
sha256sum -c reference.sha256
condor_submit -dry-run smoke.ads native-smoke.sub
job=$(condor_submit -terse native-smoke.sub | awk 'NR==1 {print $1}')
cluster=${job%.*}
condor_wait -wait 3600 "events.$cluster.log" "$job"
condor_history "$job" -af ClusterId ProcId JobStatus ExitCode ExitBySignal
python3 native_smoke.py check . --backend chtc --job "$job"
```

Check the manifest SHA on the trusted host against the copy used for the job. The collector requires the matching termination event and remapped receipt, both zero subprocess exits, both commands, and exact SHA-256 equality for *every byte* of stdout and stderr against the audit control. A missing transfer, an unmatched normal-exit record, a different report or a timeout leaves campus transport unverified. Use a fresh stage or a new cluster ID to repeat. The code never invokes `condor_submit`. [Archived raw reference controls](../../audit/method/pilot-raw/) · [Original sample and counter validation](../../audit/method/pilot.txt)
