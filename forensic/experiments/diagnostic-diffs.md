# Source statements, interventions and boundaries

## Reusing a library executable

```diff
@@ Makefile, cbp link rule (upstream 6074966, lines 44–48) @@
 cbp: $(OBJ) | lib
 	$(CC) $(FLAGS) -o $@ $^
```

The vertical bar makes the subdirectory an order-only prerequisite. GNU make invokes that submake but changes to its archive cannot make the executable out of date through this edge. The recorded counterfactual keeps every object and the archive and removes only the disposable ELF, forcing make to invoke this link recipe. A dependency-based repair would make the archive a normal prerequisite and link it after the objects and before zlib. Use the same check after editing predictor headers because the top-level target has separate, incomplete header dependencies. The upstream README explicitly directs contestants to run a clean build after changes. [Build rule](https://github.com/ramisheikh/cbp2025/blob/607496629452740887dc1b90a46834cc90dda1e0/Makefile#L31-L51) · [Upstream build advice](https://github.com/ramisheikh/cbp2025/blob/607496629452740887dc1b90a46834cc90dda1e0/README.md) · [Marker intervention](relink.sh)

## Completion status

```diff
@@ run_one, import lines 37–41 (exit-17 experiment) @@
     if $cmd "$trace" > "$log.tmp" 2>&1; then
         mv "$log.tmp" "$log"
     else
-        echo "FAILED $cfg $trace"
+        return "$?"
     fi
```

The original returns the successful status of echo. With this single change, GNU xargs exits 123 and the caller's pipefail/errexit suppresses the success footer. A child exiting zero still creates exactly one log. This diagnostic isolates child failure propagation. The independent restart and stale-output failures involve different decisions. The tag omits EXTRA and ORACLE_EXTRA from the output path. Any IPC-prefixed line or preexisting temporary path satisfies the skip. The driver documents manual cleanup of stale temporaries after a crash. [Pinned original](https://github.com/Aidan-Liaw/ece752-bfetch/blob/9dd961f14ff42f6145f684d0d5489df379c98d49/scripts/run_main.sh#L15-L50) · [Three-way test](driver-control.txt)

## Parser provenance and joins

```diff
@@ 1700180 → 131fb62, scripts/parse_logs.py, abridged @@
         m = re.search(pattern, text, re.M)
         row[key] = m.group(1) if m else ''
+    retry = dict(re.findall(r'^Retry ([^:\n]+) :(\d+)$', text, re.M))
+    for field in RETRY_FIELDS:
+        row['retry_' + field.lower().replace(' ', '_')] = retry.get(field, '')
```

The first matching legacy field and last matching retry field can refer to different executions. A record-boundary counterfactual rejects a second full-simulation IPC, header or EOF before extracting fields. A complete run also needs the expected positive instruction count and matching terminal read. Path-based trace and binary names require recorded hashes at execution. A post-hoc instruction count cannot distinguish 270 pairs in this manifest. The original stored-matrix check compares stdout/stderr after projecting out all Retry lines, checks inequalities, and uses case labels to select the reference. Rechecking actual argv, effective knobs, recorded exit status and a known positive downstream probe outcome is required to bind those checks to the intended run. [Parser source](https://github.com/Aidan-Liaw/ece752-bfetch/blob/131fb6204a4ab1305c928ee29dc9df294fe3e66d/scripts/parse_logs.py#L50-L68) · [Stored comparator](https://github.com/Aidan-Liaw/ece752-bfetch/blob/131fb6204a4ab1305c928ee29dc9df294fe3e66d/scripts/check_retry_traces.py#L130-L162) · [Original mutation and controls](../../audit/simulation/test-tag-loss.py) · [Repeated tests](gate-replay.txt)

## Historical population and denominators

```diff
@@ shadow_summary.py, import lines 23, 33–37 (diagnostic specification) @@
 traces = sorted(t for c, t in data if c == BASE and (NEW, t) in data)
+assert set(traces) == predefined_manifest
 for b in buckets:
+    assert all(data[(BASE,t)][b][0] == data[(NEW,t)][b][0] for t in traces)
     n = sum(data[(BASE, t)][b][0] for t in traces)
```

This is pseudocode for a validation boundary. The current script accepts no paired traces and prints a 200% miss rate for the directed unequal-denominator fixture. Full checks would also validate input identity, period, observation identities, and expected depth bins. In measured 26-trace v5 TAGE/true-value rows, the existing denominator happens to be equal in all 208 cells. The three-way test proves the capability to print nonsense. It leaves those equal-count cells intact. [Pinned summary](https://github.com/Aidan-Liaw/ece752-bfetch/blob/9dd961f14ff42f6145f684d0d5489df379c98d49/scripts/shadow_summary.py#L17-L37) · [Fixture and results](shadow-reader.txt)

```diff
@@ run_sens.sh, 5e7644d, comment at lines 20–22 @@
-#   bw      -W 10 and -W 20 (one 64-byte block every 10 or 20 cycles)
+#   bw      -W 10 and -W 20 (one configured L3 block per aligned bucket)
```

This unit correction leaves runs and IPC unchanged. At the reported L3 size of 128 B, W=20 allows 6.4 B/cycle averaged over saturated buckets. A comparison of IPC relative to the simultaneously slowed no-prefetch arm can hide absolute cycle changes in both arms. The executable check compares complete cycle counts for W=10/20 against unlimited per trace. [Sweep](https://github.com/Aidan-Liaw/ece752-bfetch/blob/5e7644dc08a3b2665a34be4a5c6093cbb5a440d7/scripts/run_sens.sh#L15-L23) · [Cycle pairs](bandwidth.csv)

```diff
@@ .gitignore from 9dd961f, line 12 (scope illustration only) @@
-runlts/
+/runlts/
```

The unanchored rule matches the release directory and experiment directories with the same basename. The anchored rule would cover only that top-level directory. A future artifact allowlist could include licensed simulation logs and separately exclude unavailable predictor sources. The ignore match demonstrates a mechanism that could omit reports. It cannot prove that files were present when the original group imported the project. [Git rule](https://github.com/Aidan-Liaw/ece752-bfetch/blob/9dd961f14ff42f6145f684d0d5489df379c98d49/.gitignore#L11-L13) · [Shadow driver](https://github.com/Aidan-Liaw/ece752-bfetch/blob/9dd961f14ff42f6145f684d0d5489df379c98d49/scripts/run_shadow_v5.sh)
