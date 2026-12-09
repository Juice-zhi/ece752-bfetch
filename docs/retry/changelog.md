# Changes relative to the imported simulator

The simulator sources at the start of the investigation matched `1700180`. The import `9dd961f` already contained the diagnostic retry in `BFetch::candidate`. Earlier cloud setup added the development guide, sample checks and HTCondor pilot locally. Those files are separate from this research change.

| Area | Change in this investigation |
|---|---|
| Simulated architecture | Retained the shared, ordered blocked-candidate retry before admission checks. Replaced lifetime-count modulo with a bounded phase. For representable positive intervals and before wrap of the old 64-bit lifetime count, both select the same candidates. The new sequence remains periodic for non-power-of-two intervals across that former boundary. Zero preserves the disabled policy. |
| Runtime configuration | The existing `-K probe=N` entry point now validates an entire unsigned decimal token and keeps its 64-bit value through configuration. Invalid or overflowing periods fail visibly. The experimental setting remains opt-in. |
| Instrumentation | Mark eligible requests through the queue, L1 ownership and resolution so outcomes and actual memory traffic can be attributed. Record admission losses, issue arbitration, current confidence changes, unique directly recovered PCs and subsequent ordinary passes. Initialize two existing cache statistics previously dependent on object initialization. Add retry fields to the log parser with missing-data support for historical binaries. |
| Experimental methodology | Recover the historical cohort from archived logs, show its selection rule alongside the all-trace population, and keep paired net traffic distinct from direct probe traffic. Re-run a small, fixed matrix with matched binary builds and bundled trace identities. |
| Verification infrastructure | Add controlled C++ event sequences, an assertion runner, and a trace-report comparison driver. Retain compact raw output and build identities so the baseline equivalence and repeatability checks can be reviewed independently. |
| Execution infrastructure | All new runs are local CLI simulations. Reproduction commands also cover the missing RUNLTS source build and a matched historical-cohort run on CAE. The existing batch submission and experiment drivers continue to serve their original workflows. |
| Research documentation | Add this report, decision log, metric definitions, hardware analysis, editable diagrams, provenance and presentation materials. Add research-provenance guidance to `AGENTS.md`. |
