# Native report producer and trace decoding

Invoke the exact staged command from its isolated run directory.

```sh
./simulator --campaign-input run.json trace.gz
```

The native entry point recognizes v2 only. Its parser bounds the manifest to one MiB and nesting depth 31, rejects duplicate keys, unknown members, floating point and signed manifest numbers, expands supported requests, and recomputes the canonical run ID. Actual argv has to match the sealed command. Before allocating the core it checks the running Linux x86-64 executable through `/proc/self/exe`, the actual compressed trace, supported policy combinations and compiled family. Native validation runs accept only the two digest-bound sample names and counts. Architectural data collection additionally requires the campaign supervisor's reviewed build **and run ID** registry. A self-consistent stand-alone JSON file confers no authorization to publish an architectural result. [Approval procedure](campaign.md) · [Native implementation](../../cbp2025/lib/campaign.cc)

The decoder hashes and rewinds the same opened stream. It hashes every compressed byte again while the simulator consumes the trace, verifies every gzip member and its trailer, accepts complete concatenated members, and rejects raw, truncated or trailing non-gzip data. The SHA and length at the end have to match the pre-model check. Decoded architectural records and final-piece retirements are counted at different points. Successful EOF requires agreement with the inventory on all three counts. Any late exception exits with failure. The simulator reserves the original stdout for the complete report and directs both C and C++ diagnostics to stderr. The runner separately verifies process exit, assets, captured streams, window and reported balances. [Gzip reader](../../cbp2025/lib/campaign_stream.h) · [Report consumer](../campaign/report.py)

At startup and at the end of execution, the producer reads instantiated cache capacity, ways, block sizes, latency, insertion policy, scheduler lane counts, bandwidth period, B-Fetch engine settings, initialized predictor seed and visibility policies. Controls configure the dormant B-Fetch engine to the declared inactive settings. The remaining execution and frontend fields directly control simulation through the same globals read by the core. Warmup and measured lengths in the final report are computed from the observed retirement coordinates. A difference from the sealed effective configuration aborts the run. Seed zero is the supported linked predictor initialization. [Effective configuration](../../cbp2025/lib/campaign.cc) · [Event snapshots](../../cbp2025/lib/measurement.cc) · [Metric dictionary](../campaign/report-contract.md)

## Paired SIMD destination and byte coverage

The inherited decoder records an upper SIMD lane as a second micro-op only when its encoded value is nonzero. Its original register cursor nevertheless expected two pieces for every SIMD register. A two-register load with output values `[(10,0),(20,21)]` would write the first register twice and omit the final upper value. Equal division of 16 encoded memory bytes by three truncated the last byte. The directed counterexample compiles the exact 3A reader and executes the same compressed bytes on the corrected implementation. The old reader emits register/value pairs `(32,10),(32,0),(33,20)` over three five-byte segments. The integrated reader emits `(32,10),(33,20),(33,21)` over contiguous segments of eight, four and four bytes. A base-register update gets its own final nonmemory micro-op. [Witness and original-reader oracle](tests/native_decoder.py) · [Decoder](../../cbp2025/lib/trace_reader.h)

The trace supplies a total memory width, register IDs and results. The decoder assigns consecutive equal shares of the access to ordered architectural data destinations, using integer interval boundaries, then splits each share across that destination's emitted lanes. This preserves every byte once for split loads. It retains the trace-driven, value-dependent SIMD micro-op approximation. The model does not reconstruct instruction encodings, lane-specific memory operations or general vector register values. A branch must expand to one piece so each architectural control transfer triggers exactly one predictor lookup, resolution and retirement. An encoded multi-piece branch fails because its control-transfer position among the pieces is unspecified. Incompatible records fail on decode.

## Reproduce

From the repository root, with a clean simulator commit and its reviewed dependencies installed, run the decoder check and build the sample-control executable. `W` is a fresh temporary directory. The staged files and stdout/stderr are kept out of Git by default.

```sh
set -eu
W=$(mktemp -d)
python3 remediation/integration/tests/native_decoder.py
python3 remediation/campaign/build.py --revision "$(git rev-parse HEAD)" --predictor tage-sc-l \
  --assets "$W/assets" --out "$W/build.json"
python3 remediation/integration/tests/native_manifest.py "$W/build.json" "$W/assets" --raw "$W/native"
```

The positive native test requests a half-warmed FP window, restricted issue width, finite memory bandwidth, nonzero initial retry phase, realistic core penalties, fetch-time history, resolved-prefix B-Fetch training and conservative disambiguation. It compares the resulting report with the independent v2 parser. The negative cases reseal the manifest for each parameter, identity or schema mutation so rejection tests reach the corresponding validator. Separate controls corrupt the actual file and argument vector. The decoder check covers CRC, member concatenation, partial terminal records, invalid classes, direction and register encodings. [Native interface controls](tests/native_manifest.py)

At the first integrated producer revision `4ee7d2038ff7bd11155626c90ead6daa980652eb`, the readback produced a 54-field configuration and 56 measured counters. Exactly 997,741 FP records decoded and retired. The window started at retirement 498,870 and cycle 324,576 and ended at retirement 997,741 and cycle 641,394. All 20 malformed native invocations returned failure with zero bytes on stdout. The archive includes the exact input, report, build receipt and negative diagnostics. Later source changes require their own binary and fresh run IDs. [First interface validation](evidence/native-interface-first.json.gz)

The small strict-decoder harness was also built with `g++ -std=c++17 -g -O1 -Wall -Wextra -Wpedantic` and run against the directed paired-SIMD fixture under Valgrind 3.24 Memcheck with `--track-origins=yes --leak-check=full --error-exitcode=74`. It emitted the three expected pieces with zero reported errors, zero leaked blocks and no compiler diagnostics. [Memcheck log](evidence/native-decoder-memcheck.txt)

## Candidate validation

On source `14b7ada58bd18cd1eb2dd4b59e6a0bf75218952a`, the same requested FP experiment used ELF SHA-256 `d27e7e68ec72aa35677ce00a9650a1245ace626c67415f4e05a7462d1e2d8a42`. Exactly 997,741 decoded records and retirements yielded 498,871 measured instructions over 276,841 cycles. The measured window included 5,490 B-Fetch issues, 381 retry issues and 29 memory reservation wait cycles. All 20 malformed invocations failed with empty stdout. A fresh second process produced byte-identical report SHA-256 `d485c0a4e405ed707c4feafcd9887d7be89e7c6b11627bf40c9f5948b1ee0f5e`. These observations validate the native interface on the bundled experiment. Campus host and scheduler acquisition remain separate gates. [Candidate manifest, report and negative diagnostics](evidence/native-interface-final.json.gz)

A directed component experiment introduced three mismatches at the constructor boundary. It requested four ALU lanes, a twelve-cycle memory bandwidth period and initial retry phase seven, constructed the respective components with three, nine and five, then restored every parser global to its requested value. The production readback returned the three instantiated values. Reconstructing with the restored settings matched all 54 effective fields, including the TAGE reset seed of zero. Replacing the readback's ALU component lookup with the parsed lane global made the check fail. The mutation was confined to a temporary export. [Experiment](tests/native_readback.py) · [Observed readbacks](evidence/native-readback.txt)

```sh
python3 remediation/integration/tests/native_readback.py 14b7ada58bd18cd1eb2dd4b59e6a0bf75218952a
```

The static OpenSSL archive on the validation host links auxiliary glibc dynamic-loading and name-service code, which produces static-linker diagnostics. The identity path reads files and initializes the built-in SHA-256 digest. The native producer also emits a GCC warning about ignored attributes on the function-pointer template argument for the `fclose` deleter. Neither diagnostic prevented the static ELF build, closed-stream checks or local clean runs. The campus transport test must execute the exact staged ELF under the target worker runtime.

## Release replay

The static `87cf775` release ELF, SHA-256 `a5892f22f6acf44c59758af98170c5c03c84fe29eb99786e59656264ca74244a`, passed the same half-warmed FP manifest and all 20 rejection controls. Both fresh processes emitted the same report SHA-256 `9afd7f2af1602ce158330d87b8c7ba65e8374b0cf2056b91c29911873d67d6b1`. Effective settings, counters, termination and window matched the `14b7ada` candidate. A separate rebuild from the release source returned the three deliberately changed component values, matched all 54 effective fields after restoring the constructor settings, and detected the erroneous parser-global readback. [Release native report and negative diagnostics](evidence/release-native-interface.json.gz) · [Component readback and mutant](evidence/release-native-readback.txt)
