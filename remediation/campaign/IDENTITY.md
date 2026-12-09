# Experiment identity and build provenance

The integrated v2 contract, approval procedure, operating commands and protocol amendments are in [Task 4](../integration/campaign.md). Run the historical v1 reproductions in this report from the [immutable Task 3C revision](https://github.com/Aidan-Liaw/ece752-bfetch/tree/cf91cf582542281e1ce7fb59e78f830dd9eda29c).

A plan declares a Cartesian product of a named trace population and a list of requested configurations, on one build and for one purpose. The default validation path regenerates the full product. A worker consumes one run from that plan. The expanded run is the manifest staged as `run.json`. Runs with the same content can be reused across overlapping cohort plans. Each analysis still checks its entire declared population.

## Encoding and identities

Use UTF-8 JSON. Objects have unique keys. Arrays preserve order. Numeric fields are integers with explicit bounds. Floats, nonfinite values, unknown fields, ambiguous booleans and duplicate keys are rejected. The Python canonical encoding uses sorted keys, ASCII escapes, compact separators and no terminating newline. SHA-256 below covers exactly those bytes. A newline in a human-readable file changes its file checksum, while its canonical object digest stays the same.

| Object | Contents covered |
| --- | --- |
| Run ID | SHA-256 of the whole run object excluding `run_id`. Includes purpose, build, trace, requested and effective settings, report schema and exact argv. |
| Campaign ID | SHA-256 of the whole plan excluding `campaign_id`. The schema is `bfetch-plan-v1`. Trace records in `matrix.traces` sort by name, `matrix.configs` by canonical bytes, expanded `runs` by run ID. |
| Build | Full Git commit and tree IDs, cleanliness of the source actually compiled, executable SHA-256 and byte length, build commands, toolchain identity, native dependencies, target and linkage, linked core predictor family, admitted lookahead predictors and review evidence. |
| Trace | Stable case-sensitive category/name.gz, compressed byte length, SHA-256 of the complete **compressed** input and expected decoded macroinstruction count. |
| Report | Run pins `bfetch-report-v1`. Worker starts `["./simulator","--campaign-input","run.json","trace.gz"]` in an isolated directory and retains the resulting streams. The producer must derive its emitted settings from initialized machine state and count decoded and retired instructions independently. |

In the asset store a file's basename is its full lowercase SHA-256. Filenames on the submit host do not enter identities. Content-addressed files, declarations and accepted attempts are immutable. To change a configuration, generate and register another plan. The runner and aggregator must be given the same pinned plan. Preserve a copy of the campaign ID, exact plan, campus inventory checksum, protocol and analysis software revision in a separate preregistration record before starting runs. The validator can detect a missing cell and a modified-and-resealed plan when supplied that independently recorded ID.

```bash
python3 remediation/campaign/manifest.py check "$plan" --expect-id "$registered_campaign_id"
```

For an architecture draft use `check --draft` with the same independently recorded ID. Execution always uses the stronger check internally. Anyone who controls the independent preregistration and the inputs can replace the experiment. A checksum supplies content integrity only within that trust boundary.

## Source and build record

`build.py` extracts only tracked cbp2025 files from the supplied immutable commit into empty scratch, checks for prebuilt objects, builds the library and predictor objects, then explicitly links them with static zlib and C++ runtime libraries. This avoids a stale executable from the historical top-level Makefile. The clean flag describes this exported source, independent of ignored objects or uncommitted edits in the caller's checkout. Require the intended changes to be committed before naming a revision. Keep the repository containing the commit and the entire build asset store.

The build uses an explicit PATH, C locale, UTC and the source commit timestamp. It records compiler, frontend, assembler, linker, archiver and make identities, native package versions, files reported by GNU ld, full compile/link logs and an ELF machine/interpreter/dependency check. SourceArchive SHA-256 can be reproduced by repeating the same Git archive command. Dependency entries ending in `_log_sha256` and `package_inventory_sha256` name blobs in the asset store. Other absolute-path digest entries identify native static link inputs on the build host. A changed toolchain, flags or dependencies creates a new build identity. Rebuild with a reviewed static recipe targeting Linux x86-64. A future dynamic/container recipe requires an equivalent validated runtime identity and a new capability review.

The transport fixture is an interpreted standalone program. Its script bytes are its full executable source. The plan identifies its Git checkout, cleanliness, script digest and Python language dependency. The planner's Python version in the record identifies the planning process. Runtime information belongs in the worker receipt. Transport results cannot enter a performance analysis as architectural observations.

## Configuration dictionary

The request is a sparse typed object. Its mandatory keys are `prefetch`, `predictor` and `retry_period`. Omitted fields take the exact defaults in manifest.py. The derived effective object expands the complete campaign parameter contract below. The producer reports what it actually installed. Changing a default or field semantics requires a versioned contract and corresponding parser tests.

| Requested setting | Effective interpretation and accepted values |
| --- | --- |
| prefetch, predictor | `bfetch` with a lookahead predictor explicitly supported by this build, one of oracle, tournament, tage-sc-l, runlts. For `none` or `stride`, require predictor `none`, period and phase zero. Each B-Fetch configuration disables stride. |
| retry_period, retry_phase | Unsigned integer period up to 2^64−1. Zero disables retry and requires phase zero. Otherwise phase is the initial blocked-opportunity counter in [0, period). Exercise exact global-counter semantics, including phase wrap, in the producer. |
| core_branch_predictor, seed | `perfect` (default) or a supported real fetch predictor `tage-sc-l` or `runlts`. The compiled family (effective `compiled_core_family`) comes independently from the build recipe. Even under perfect core timing the predictor still executes and its prediction feeds B-Fetch. A realistic core must match that compiled family. Seed is a 32-bit unsigned integer, default 0. Producer must initialize all RNG streams from the declared policy, including lookahead-private state. |
| warmup | `none` (cold full trace), `half` (floor(N/2) warmup), or an exact positive instruction count less than N. Effective warmup_instructions and measurement_instructions sum to expected decoded N. A warmup retains state. Both endpoints and cycle differences must be reported for that window. |
| memory_cycles_per_block | Whole service cycles per LLC-block transfer, default 0 (unlimited), maximum 65535. Distinct from the fixed unloaded memory latency of 150 cycles. |
| fetch_width, ldst_lanes, alu_lanes, window_size, pipeline_fill_latency | Defaults 16 fetched instructions/cycle, 8 load/store lanes, 16 ALU lanes, 1024 window entries, 10 fill cycles. Each is a positive integer up to 65536. |
| bfetch_width, brtc_entries, mht_entries | Defaults 4 lookahead branches/cycle, 4096 branch-target entries and 2048 memory-history entries. Same positive bounds. Table sizes must be powers of two. |
| icache, l1, l2, llc | Complete object per overridden level with bytes, ways, block_bytes, and latency_cycles for data caches. Positive powers of two for geometry, at least one set. Initial geometries (bytes/ways/block bytes/latency cycles) are 131072/8/64 for I$, 131072/8/64/3, 4194304/8/64/12, 33554432/16/128/50. Line sizes fixed in v1. |

Fixed effective settings include fetch stop and I-cache policy, max 16 branches/bundle, indirect prediction, write allocation, prefetch insertion, perfect-cache disabled, execution/dispatch/memory latencies, B-Fetch depth/confidence/filter, shadow disabled, value prediction off, misprediction reduction zero, epoch length and logging. The literal key/value listing in `manifest.FIXED` is part of v1. Preserve the exact sparse request as well as its derived effective form. The matrix rejects two requests that expand to the same effective cell. Architectural integration must add explicit fields for any new queue geometry, arbitration, ordering, timing or phase semantics exposed by the corrected model. The source tree binds compile-time choices.

## Campus binding and draft commands

Run from the repository root. Set `workdir` to a fresh absolute writable directory outside the source tree, `campus_corpus` to the authorized training directory, and `source_sha` to the reviewed full 40-hex commit. The build requires GNU make/g++, GNU ld/readelf, zlib and static system development libraries, plus dpkg-query or RPM. Quota must accommodate the complete asset store and a temporary copy of the largest input. Commands may use an independently delivered campus inventory in place of the inventory-generation step.

```bash
set -eu
mkdir -p "$workdir"
c=remediation/campaign
python3 "$c/manifest.py" inventory --traces "$campus_corpus" --out "$workdir/inventory.json"
sha256sum "$workdir/inventory.json"
python3 "$c/build.py" --revision "$source_sha" --predictor tage-sc-l \
  --assets "$workdir/assets" --out "$workdir/build.json"
python3 "$c/protocol.py" primary --predictors oracle tournament tage-sc-l > "$workdir/configs.json"
python3 "$c/manifest.py" plan --population training105 --inventory "$workdir/inventory.json" \
  --traces "$campus_corpus" --configs "$workdir/configs.json" --build "$workdir/build.json" \
  --assets "$workdir/assets" --out "$workdir/primary.json"
python3 "$c/manifest.py" check --draft "$workdir/primary.json"
```

Register the inventory SHA-256 outside the result store, obtain or verify a second independently supplied copy if available, and confirm `sha256sum` against that registration before binding. Inventory creation checks all 105 upstream names, archived compressed byte counts and instruction-count declarations. Subsequent staging checks each selected trace byte-for-byte against the frozen hash. First enrollment from a single source establishes a local byte reference and cannot establish historical origin or detect an upstream replacement of equal size and count. A recompression changes the input identity. Document any corpus discrepancy and keep that trace unresolved until adjudicated. No corpus is included here.

Build a separate RUNLTS draft from the same source only after the modified predictor source is available. Select `--predictor runlts` and generate a config list using `--predictors runlts`. Build capabilities denote possible predictors; review determines which may run. A build record can narrow capabilities to the reviewed subset. The linked core-family gate is mandatory even when the lookahead is oracle or disabled and the timing mode is perfect. Require hash-bound simulator, structured-report, linked-core (`core:tage-sc-l` or `core:runlts`) and per-admitted-lookahead review artifacts and register the complete approved build object digest in a reviewed integration commit. Store and distribute those artifacts with the registration. This checkpoint's approved-build set is empty. Self-declared evidence hashes, a different executable, a hand-edited plan, or selecting a planning-only flag cannot authorize an architectural worker.

[Observed static build record](examples/audit-static-build.json) · [Requested oracle conditions](examples/oracle-primary.json) · [Machine validation and defaults](manifest.py) · [Native recipe](build.py) · [Identity fault tests](tests/test_manifest.py)
