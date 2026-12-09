# Execution, evidence and recovery

Run these commands from the checkout root, with the frozen plan, content-addressed inputs, and a dedicated result directory. The worker is designed for Linux, Python 3.9+, a writable private scratch area and a filesystem supporting atomic rename, advisory locks and directory fsync. Set `TMPDIR` to authorized local scratch before starting on a CAE host. HTCondor execution uses `_CONDOR_SCRATCH_DIR` when set.

```bash
c=remediation/campaign
work=$(mktemp -d)
python3 "$c/manifest.py" demo --smoke --assets "$work/assets" --out "$work/plan.json"
python3 "$c/runner.py" run "$work/plan.json" "$work/results" --assets "$work/assets" --workers 2 --timeout 120
python3 "$c/runner.py" status "$work/plan.json" "$work/results" --assets "$work/assets"
```

Each slot launches one independent simulator OS process. Parent threads supervise the processes and handle waits and I/O. A simulator sees `./simulator --campaign-input run.json trace.gz` in its private scratch directory with stdin closed, fixed PATH, UTC, and C locale. The process timeout starts at launch. Copying, validating and publishing are outside that deadline. The runner hashes private copies before and after a successful execution. Reuse, status, import and aggregation verify the retained asset store as well. Keep the plan and those assets for the entire evidence-retention period.

## Publication

| Path in RESULTS | Role |
|---|---|
| `runs/<run_id>/lock` | Stable inode for nonblocking exclusive flock. Kernel drops the lock at supervisor exit. |
| `runs/<run_id>/attempts/<attempt_id>/run.json` | Canonical run document. |
| `.../<attempt_id>/{stdout,stderr}` | Separate unmodified raw byte streams. |
| `.../<attempt_id>/receipt.json` | Execution identity, arguments, environment, observed exit, staged asset hashes, raw stream hashes and disposition. |
| `.../<attempt_id>/imported-receipt.json` | Source receipt retained when importing a validated scheduler return into a new local attempt. |
| `runs/<run_id>/current.json` | Atomically replaced pointer binding the run, current attempt and its receipt digest. |
| `runs/<run_id>/conflict.json` | Persistent exclusion after independent valid returns with different stream hashes. |

A fresh attempt publishes its pending pointer before executing the command. Publication fsyncs the evidence and atomically replaces the pointer with a sealed receipt reference. An observer accepts data only after recomputing the receipt and raw hashes, checking metadata semantics, reparsing the single report and checking its trace/configuration/window against the expected run. The report carries the run ID, echoes effective settings, and independently identifies the trace and executable. Import rechecks copied bytes before updating the destination. The destination receipt seals the original worker receipt and its transfer-origin descriptors. Each attempt records host, kernel, machine, supervisor Python version, and system Python path and digest for interpreted workers. Within a verification pass, each content-addressed asset is hashed once; device, inode, size, mtime and ctime guard reuse and are checked again at the end. A fresh verification pass reads the bytes again. These are consistency checks on a research workspace whose programs and writers are trusted. An attacker with write access to every plan, asset and receipt can replace evidence.

## Dispositions

| State | Interpretation and action |
|---|---|
| missing | Expected run directory absent. Start or resume the same plan. |
| incomplete | Directory has no published attempt, or owner has only published a pending pointer. Check the driver or Condor event log for a live attempt. |
| failed | Recorded execution failed, timed out, or was interrupted. Examine the receipt and stderr. Resolve the cause and resume. |
| invalid | Raw output, metadata, asset, configuration, disposition or report fails validation. Preserve the evidence. Restore the pinned input or exact binary if damaged. Resume in the same store for that plan. An independent-output conflict requires investigation in a new result store. |
| valid | The selected receipt, current raw outputs, parsed metrics, import evidence and pinned inputs passed revalidation. Resume reuses the same attempt. |

To resume, repeat the exact `run` command above. A failed or interrupted attempt is retained by ID when the next one starts. Concurrent launchers never own the same run concurrently. A loser reports a nonzero exit if a required run is busy. Rerun status after the owner finishes. Keep manifests, assets, scheduler logs and derived outputs **outside** RESULTS. Coverage compares the expanded manifest with all entries in the store, flags unexpected jobs, and requires every expected run to be valid. Different plans can have overlapping run IDs. Use a separate result root per frozen plan. The driver exits nonzero on worker failure, interruption, incomplete coverage or foreign results.

SIGTERM and SIGINT stop new work and kill running simulator process groups. A Linux parent-death signal also kills the direct simulator if the driver is killed abruptly. The supported worker is a foreground simulator and must finish writing before it exits. Private scratch is removed after handled attempts. A machine crash or SIGKILL can leave a private `bfetch-<attempt_id>-*` scratch directory in TMPDIR or execute scratch. After confirming the owner and simulator have stopped, remove only that obsolete scratch directory. Leave lock inodes in place. Unlinking a lock held by another process can admit two owners. Shared filesystem lock and rename behavior requires a campus smoke test. Keep CAE execution on one authorized machine with local scratch. Let HTCondor schedule independent remote sandboxes and collect returned attempts on the access point.

Preserve each HTCondor return until import, coverage and independent analysis finish. When two validated returns disagree, `conflict.json` preserves the receipts and invalidates the canonical run, including on later resume. Diagnose from both raw returns before authorizing a new execution. A lost sandbox can be rerun from the frozen manifest. No simulator checkpoint is assumed.

## Executable witnesses

```bash
python3 -m unittest discover -s remediation/campaign/tests -p 'test_runner.py' -v
```

The tests launch real controlled OS processes. They record overlap and verify the cap and reuse, race two drivers against one run, interrupt and kill a driver mid-execution, enforce a deadline, inject exit 17 and zero-byte stdout, leave temporary evidence, alter retained assets, replace raw/receipt bytes, re-seal wrong exit/argv/hash metadata, inject an unexpected run, and import conflicting independently valid returns. Receipt and report tests complement independent expected-set checks. All performance-like counters from these test workers are synthetic.
