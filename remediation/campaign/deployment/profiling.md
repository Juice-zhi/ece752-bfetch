# Measuring single-host throughput and sizing requests

The integrated v2 contract, approval procedure, operating commands and protocol amendments are in [Task 4](../../integration/campaign.md). Run the historical v1 reproductions in this report from the [immutable Task 3C revision](https://github.com/Aidan-Liaw/ece752-bfetch/tree/cf91cf582542281e1ce7fb59e78f830dd9eda29c).

The unit of work is one independent single-threaded simulation. A worker runs one simulator at a time. Select a concurrency bound on the target workstation from successful simulations per elapsed hour, peak resources and responsiveness. Operation of the profiler can be checked using bundled data. Obtain campus sizing evidence with the validated candidate build, representative trace lengths, largest compressed input, and high-memory predictor/architecture combinations. Set the environment variables and create `camp` and `trial` as in the [CAE guide](cae.md).

## Run a clean trial

```bash
set -eu
python3 "$camp/manifest.py" demo --assets "$trial/assets" --out "$trial/profile-plan.json"
python3 "$camp/deployment/profile.py" "$trial/profile-plan.json" "$trial/assets" "$trial/w1-test" --workers 1 --timeout 120
python3 "$camp/deployment/profile.py" "$trial/profile-plan.json" "$trial/assets" "$trial/w2-test" --workers 2 --timeout 120
cat "$trial"/w?-test/profile.json
```

Each trial needs a new directory. Profile and retain failures. The driver measures a fresh run from staging through output and driver-side verification. It then launches an independent `status` invocation. A failed run, failed coverage check or change to manifest bytes rejects the trial. The profile records argv, file hashes, timing, process resource counters, host affinity/topology, visible cgroup v2 limits and sampled scratch usage. The directory holds the expected jobs, process receipts and raw outputs through its referenced matrix, asset store and `results/`. Archive the matrix and assets with the trial or provide their content-addressed locations. The profile JSON binds the separately captured status output by hash. A trial without a completed profile needs investigation.

Each accepted trial reports `validated_jobs_per_hour`, computed as 3600 × expected validated run count / `wall_s` only after strict full coverage. Compare the same frozen work list at each candidate worker count, including a fixed mix of I/O and compute demand. Use enough distinct jobs to saturate the largest candidate for several waves. The transport fixture cannot rank a 20-core workstation. Run at least three clean trials per candidate, rotate candidate order and report median throughput, spread, host load and failures. Report cold-start and warm-page-cache trials separately, with immutable inputs and identical staging logic. Avoid system-wide cache flushes on shared machines. Do not count cached completed jobs. Record a repeated trial as a resource observation, keeping architectural aggregation keyed to the original run IDs.

## Inspect the resource envelope

1. Inspect `lscpu -e=CPU,CORE,SOCKET,NODE,ONLINE`, `taskset -pc $$`, and the affinity list in the profile. Count distinct socket/core pairs available to this process. Identify SMT siblings. On a 20-physical-core host, the process can have fewer allowed CPUs, or more than 20 logical CPUs with SMT. Check `cpu.max` in the leaf and ancestor cgroups. For a finite quota, divide quota by period to obtain a ceiling in CPU equivalents. Missing cgroup fields need inspection on that host. Compare `cpu.stat` throttled time before and after a timed trial when applicable.
2. At one worker, profile the heaviest candidate in each trace/predictor family. `largest_process_rss_kib` is the Linux resource-usage high-water mark of the largest reaped process. Measure simultaneous siblings separately. Record simulator plus launcher overhead using a trial in an allowed dedicated cgroup when available (`memory.peak`, `memory.events` and `memory.current`), or compare `max_sampled_tree_rss_kib` across long runs. The profiler follows Linux worker threads and samples the RSS of their descendant processes. Sum simultaneous worker RSS conservatively, allowing for shared mappings. Linux host `MemAvailable` includes unrelated activity. Also inspect the most restrictive finite cgroup `memory.max` minus that group's current use. A parent cap applies to all siblings.
3. Preserve capacity for the OS, interactive work, launcher and site limits. Set a memory bound to floor(usable memory after reserves / conservative peak bytes per worker). Measure the worst active scratch footprint including binaries, compressed inputs, staged private copies, startup/unpacking, attempt outputs and previous failures retained on disk. `max_observed_results_plus_scratch_file_bytes` samples regular files in the result store and the private `TMPDIR` used for live staging and counts hard links once. It excludes other paths, filesystem block rounding and files that exist only between samples. Inspect `du -sh`, `df -hP`, quotas and file counts over time, plus staging/CAS outside the store. Bound by both scratch capacity and available inodes. For larger trials increase `--sample-seconds` to limit monitoring overhead.
4. Start at one worker. Try 2, 4, 8, then intermediate counts within the measured CPU, memory, disk, site and foreground-user limits. Run enough independent jobs to occupy every worker. Try using SMT siblings only if capacity remains and the measured total throughput improves. For a physical-core-only comparison, use `taskset -c CPU_LIST python3 ...` with one allowed logical CPU per physical core from the topology. Keep this list with the result. Report paging/swap (`vmstat 1`), CPU utilization/throttling and input I/O waiting. Stop increasing the limit on memory pressure, swapping, disk errors or degraded interactivity. Choose the smallest count achieving the stable throughput plateau.

## Derive CHTC requests per sequential group

Set `request_cpus = 1`. Include the Python interpreter/launcher and actual staged executable, its libraries, trace and any decompression in measurements on a matched execution environment. For an initial estimate use 1.25 × the largest measured simultaneous job RSS and 1.25 × the largest total sandbox footprint, rounded up to whole MiB. Require at least the byte sum of the guaranteed staged files, worker and expected return data. Keep persistent storage and temporary scratch budgets separate. For sequential grouping, scratch may include accumulated completed member outputs. Use transfer byte totals and CHTC event-log resource usage for a few representative successful campus jobs to revise the estimates. The margin is a planning assumption. A hold, eviction or memory-heavy outlier can require a larger class or smaller group. The small fixture defaults cannot size a corpus job. [CHTC submission and event-log resource accounting](https://chtc.cs.wisc.edu/uw-research-computing/htcondor-job-submission/) · [CHTC resource units](https://chtc.cs.wisc.edu/uw-research-computing/condor-submit-quick-ref/)

## Retained cloud measurement

One cold result directory at clean revision `54c632d037890a91cc1c035751da3f6fa394e502` held the two required transport-fixture arms on the bundled integer trace. At two workers, both the run and the independent coverage check exited zero. Across 0.990 s of measured driver time, the largest process used 62,080 KiB peak RSS. Sampling at 0.05 s observed up to 110,172 KiB concurrent process-tree RSS and 2,818,781 bytes of private scratch plus result files. The supervisor collected 19 periodic samples. These values describe the cloud machine and Python fixture. They do not estimate native-simulator memory or campus throughput. The archive includes the frozen plan, profile, separate raw worker streams, manifests, receipts, current pointers, and run/status stdout and stderr. Its sample input and controlled executable come from the pinned Git tree. [Observed cloud trial](evidence/linux-profile.tar.gz)

Verify from the repository root. The commands recreate the asset store from the exact source snapshot and compare a fresh independent status check to the stored bytes.

```bash
set -eu
rev=54c632d037890a91cc1c035751da3f6fa394e502
archive=remediation/campaign/deployment/evidence/linux-profile.tar.gz
echo "1b689b0d746c36d04fc63cbb1d6ae9aedab61acf12f3b3f7b9288659f6cd937d  $archive" | sha256sum -c -
verify=$(mktemp -d)
tar xzf "$archive" -C "$verify"
git worktree add --detach "$verify/source" "$rev"
mkdir "$verify/assets"
for path in remediation/campaign/fixtures/simulator.py cbp2025/sample_traces/int/sample_int_trace.gz; do
  file="$verify/source/$path"
  digest=$(sha256sum "$file" | cut -d' ' -f1)
  cp "$file" "$verify/assets/$digest"
done
python3 "$verify/source/remediation/campaign/runner.py" status "$verify/plan.json" "$verify/w2/results" \
  --assets "$verify/assets" > "$verify/fresh-status.json"
cmp "$verify/w2/status.stdout" "$verify/fresh-status.json"
cat "$verify/w2/profile.json"
python3 "$verify/source/remediation/campaign/deployment/test_profile.py"
```

To repeat the measurement on the same plan and input bytes, run the command below. Observed timings, memory, attempt IDs and host context are specific to each trial.

```bash
python3 "$verify/source/remediation/campaign/deployment/profile.py" "$verify/plan.json" \
  "$verify/assets" "$verify/new-trial" --workers 2 --timeout 120 --sample-seconds 0.05
```
