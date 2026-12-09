# CHTC transfer and collection

Use the access point assigned to the project, recorded in the account welcome message. Submit from an approved directory under the access point's home filesystem. Run simulations on an execute point. Fair-share priority, slot matching, job resource requests and current demand determine concurrency. At the time of review the default running-time limit was 72 hours per job. Record the applicable site limits and scheduler version at submission. Site and HTCondor sources checked 2026-11-30 (America/Chicago). [CHTC system overview](https://chtc.cs.wisc.edu/uw-research-computing/htc-overview/) · [Connecting](https://chtc.cs.wisc.edu/uw-research-computing/connecting/)

## Store and move inputs

Use only inputs the group is permitted to store at the selected site. The CHTC transfer guide recommends ordinary file transfer from home for individual inputs below roughly 1 GB. The audit's training metadata puts each compressed training trace below that threshold. Check actual lengths, total quota and inodes. The generator uses native HTCondor transfer, storing one copy per asset digest in the submit stage, with a packet for each group and separate output directories. Include the authoritative asset store, submit stage, returned bundles, import store, logs and backup in the access-point space estimate. A login host filesystem's free space can exceed the user's quota. Check aggregate quota before staging the complete plan. If it exceeds available space, use an approved storage allocation or validate a partitioned staging workflow that retains the full expected-run set before proceeding. Keep an off-cluster master. [CHTC file transfer guide](https://chtc.cs.wisc.edu/uw-research-computing/htc-job-file-transfer/) · [Audit of trace sizes](../../../audit/method/README.md)

For new inputs of 1–30 GB, CHTC recommends `osdf:///` with personal staging. Its caches can serve old bytes under a reused path. Keep a digest in each path and recheck transferred bytes at execution. For 30–100 GB or shared group staging, use the applicable `file:///staging/...` syntax and require `HasCHTCStaging == true`. Coordinate larger files with CHTC. Those modes need a corresponding tested transfer adapter before using them with this generator. Submitting from `/staging`, relying on an execute-side `/proj` mount or modifying inputs in place breaks the assumptions of these commands. [CHTC storage tiers, transport and caching](https://chtc.cs.wisc.edu/uw-research-computing/htc-job-file-transfer/) · [Staging larger data](https://chtc.cs.wisc.edu/uw-research-computing/file-avail-largedata/)

## Prepare one fixture job

These commands are for a subsequent campus transport smoke. They execute a controlled worker twice against bundled data. For the separate compiled-ELF test use the [native smoke procedure](../native-smoke.md), which checks the two complete legacy outputs against fixed audit hashes. For a same-plan comparison, copy the frozen plan and digest-named assets from the CAE trial instead of regenerating them. Record the exact Python interpreter on each site. The generated job needs Python 3.9+ with its standard library on the execute point and the bundled fixture expects `/usr/bin/python3` with zlib. Native work additionally needs x86-64 Linux and its contracted ISA and ABI. A portable static ELF or matching dynamic runtime needs verification on real execute points. CHTC supports containers for reproducible runtimes. Using a container for validated performance requires integrating and recording the image digest, runtime and transfer requirements. [CHTC software deployment](https://chtc.cs.wisc.edu/uw-research-computing/software-overview-htc/)

On the assigned access point, use a clean clone pinned as in the [CAE guide](cae.md), with Bash at the repository root. Either make the demo plan here or transfer it by `scp`/Globus. Keep the path printed below for reconnects. A fresh stage is required for each submission.

```bash
set -eu
umask 077
camp=$PWD/remediation/campaign
transport=$(mktemp -d "$HOME/bfetch-smoke.XXXXXXXX")
echo "$transport"
quota -vs
condor_version > "$transport/condor-version.txt"
python3 "$camp/manifest.py" demo --smoke --out "$transport/plan.json" --assets "$transport/assets"
python3 "$camp/condor.py" prepare "$transport/plan.json" "$transport/assets" "$transport/stage" \
  --group-size 2 --memory-mib 256 --disk-mib 128 --timeout 120
cd "$transport/stage"
test "$(wc -l < jobs.txt)" -eq 1
condor_submit -dry-run "$transport/site.ads" campaign.sub
```

Inspect the site-expanded command, input list, return directory, Linux x86-64 requirements and resources. The 1 CPU, 256 MiB RAM and 128 MiB scratch in this example are initial smoke requests. Derive production requests from the [profiling guide](profiling.md). The ClassAd dry run performs no dispatch. The local `expand` and `replay` commands (with `collect --offline-replay` for simulated returns) use the official Python bindings and a fresh local sandbox. Both leave campus matchmaking, transfer and retrieval unverified. [HTCondor submit reference](https://htcondor.readthedocs.io/en/25.0/man-pages/condor_submit.html) · [CHTC workflow with HTCondor](https://chtc.cs.wisc.edu/uw-research-computing/htcondor-job-submission/)

## Campus-only submission and retrieval

The following block actually submits **one** transport job. Execute it only in the subsequent campus test. The first command limits expansion to one process. Continue in the same shell.

```bash
submission=$(condor_submit -maxjobs 1 -terse campaign.sub)
echo "$submission" > "$transport/submission.txt"
cluster=${submission%%.*}
case "$cluster" in ''|*[!0-9]*) echo "inspect submission.txt" >&2; exit 1;; esac
condor_q "$cluster"
condor_wait -wait 900 "logs/$cluster.events"
condor_history "$cluster" -attributes ClusterId,ProcId,JobStatus,ExitBySignal,ExitCode,BfetchSubmissionId,BfetchPacket,RemoteWallClockTime,CommittedTime,MemoryUsage,DiskUsage,BytesSent,BytesRecvd,NumJobStarts -json > "logs/$cluster.history.json"
python3 - "$cluster" "logs/$cluster.history.json" <<'PY'
import json, sys
with open(sys.argv[2]) as f:
    ads = json.load(f)
if (len(ads) != 1 or ads[0].get("ClusterId") != int(sys.argv[1]) or ads[0].get("ProcId") != 0
        or ads[0].get("JobStatus") != 4 or ads[0].get("ExitBySignal") is not False
        or ads[0].get("ExitCode") != 0):
    sys.exit("No single, normally completed, exit-0 transport job in history")
PY
python3 "$camp/condor.py" collect "$transport/plan.json" "$transport/assets" "$transport/stage" "$transport/results"
python3 "$camp/runner.py" status "$transport/plan.json" "$transport/results" --assets "$transport/assets"
```

If the wait times out, keep the stage and run `condor_q "$cluster" -better-analyze` and `condor_q "$cluster" -hold`. Inspect the event log, stdout/stderr and return directories. Queue wait time is independent of the per-simulation timeout. Rerun the wait/history/collect checks for the original cluster when ready. A returned bundle with a valid checksum can still originate from a failed group. Verify scheduler disposition, exact expected identities and validated raw outputs before attributing a campus observation. A delayed history entry leaves this campus smoke pending. Keep the original job identifiers and their event-log transfer information alongside all receipts. [CHTC job monitoring and holds](https://chtc.cs.wisc.edu/uw-research-computing/htcondor-job-submission/)

From the destination research machine, set `CHTC_LOGIN` to the assigned `user@access-point`, `REMOTE_TRIAL` to the absolute printed path and `ARCHIVE_DIR` to an existing private directory with capacity. A fresh destination avoids mixing acquisitions.

```bash
set -eu
: "${CHTC_LOGIN:?}" "${REMOTE_TRIAL:?}" "${ARCHIVE_DIR:?}"
retrieved=$(mktemp -d "$ARCHIVE_DIR/bfetch-return.XXXXXXXX")
rsync -a "$CHTC_LOGIN:$REMOTE_TRIAL/" "$retrieved/"
python3 remediation/campaign/runner.py status "$retrieved/plan.json" "$retrieved/results" --assets "$retrieved/assets"
```

Back up the plan, build record, assets or their verified archive locations, raw attempts, event log, site-expanded ad, submission details and history before releasing staging space. Generate derived tables/figures on the collection machine. Follow campus data-movement guidance for the appropriate transfer endpoint for the selected filesystem. [CHTC transfer between computers](https://chtc.cs.wisc.edu/uw-research-computing/transfer-files-computer/)

## Choosing a group size and recovering work

Compare group size 1 with a small group sharing the same build and trace. For K configurations and maximum group size G, native input transfer sends roughly ceil(K/G) × (trace bytes + executable bytes) per trace before any retransmission. Measure actual bytes, queued and running duration and resource peaks from job logs. `--group-size 1` isolates scheduler failures most narrowly. A larger sequential group reuses the transfer while keeping a separate validated attempt per scientific run, with `request_cpus = 1`. Short tasks can spend more time matching, starting and transferring than executing. Select the smallest group that amortizes these costs within the measured time and scratch limits, and retain the ungrouped benchmark. The current pair's two configs test the grouping contract. It takes campus measurements to choose a production group size.

A job runs in isolated execute scratch with `should_transfer_files = YES` and `when_to_transfer_output = ON_EXIT`. HTCondor may evict it. A later match starts that group again, losing untransferred progress. No simulator checkpoint is assumed. The design exchanges a bounded amount of redo for simple transfer and independent validation. A normally exited group with failures can still return the successful members. Preserve the old stage, inspect failures and import all validated members. After the original jobs have finished, generate a fresh stage using the **same complete plan** and `--resume-from "$transport/results"` plus the original size, resource and timeout arguments. New attempts and conflict checks preserve identity. Reconcile against the complete plan after collecting each wave. For a live eviction drill use a separate long-running transport fixture with permission and a specific test job ID in `condor_vacate_job`. Keep the event log showing eviction, rematch and completion. This remains a campus validation item. [HTCondor transfer at exit and eviction](https://htcondor.readthedocs.io/en/latest/users-manual/file-transfer.html) · [CHTC checkpoint and eviction guide](https://chtc.cs.wisc.edu/uw-research-computing/checkpointing/)
