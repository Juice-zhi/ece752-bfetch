# B-Fetch diagram atlas

The SVGs are presentation copies. Edit the Mermaid or WaveDrom source and regenerate them using the commands below. In the flowcharts, blue boxes show existing datapaths, green boxes implement retry admission and tan boxes show oracle or measurement machinery. Dotted arrows carry oracle inputs or diagnostic information. Arrow direction denotes data or control dependence. It does not assign a cycle latency.

| Zoom | Question | Editable figure |
|---|---|---|
| 1 | Where does retry enter B-Fetch? | [System overview](overview.mmd) · [SVG](overview.svg) |
| 2 | Why can an otherwise promising load stay suppressed? | [Original filter](original-filter.mmd) |
| 2 | What does a retry change at the filter? | [Filter with retry](retry-filter.mmd) |
| 3 | Which admitted probes issue and train? | [Admission through L1D feedback](admission-lifecycle.mmd) |
| 3 | What state and logic implement the grant? | [Fixed one-in-64 hardware](retry-hardware.mmd) · [SVG](retry-hardware.svg) |
| 3 | Which values can address generation see? | [Pipeline timing, WaveDrom](pipeline-timing.json) · [SVG](pipeline-timing.svg) |

**System overview.** A branch starts a walk when the engine is free at decode. Tournament and core lookahead advance private history. The oracle uses trace direction and target. Committed branches and loads train BrTC and MHT respectively. The MHT supplies the origin PC, register and learned address information. True load addresses flow to accuracy diagnostics. The retry gate sees the candidate's filter decision and global phase. [Lookahead, generation and training](../../../cbp2025/lib/bfetch.h)

**Original and modified state diagrams.** “Allowed” and “blocked” are classifications for one PC obtained by summing three hashed, untagged counters. Each saturates over 0–7. At the default threshold, two unused evictions from an isolated PC take its counters from (2,2,2) through (1,1,1) to (0,0,0). With probing disabled and no pending or aliased feedback, subsequent blocked attempts leave that PC suppressed. The phase grant leaves confidence untouched. A later useful fill can move the PC back to allowed. Either classifier may persist after an update when the sum stays on the same side of the threshold. An older request or a different PC sharing buckets can also change the classification. [Filter state and feedback](../../../cbp2025/lib/bfetch.h)

**Request lifecycle.** A blocked candidate consumes its turn before duplicate and capacity checks. Eligibility alone supplies no L1D feedback. Queue putback preserves the same request. A probe that reaches an existing L1D tag leaves the original owner in place. A new L1D line stores the originating PC for future feedback. The first demand that hits its tag counts as use, including a demand that must wait for data. An untouched eviction counts as unused. At trace end a queued or resident request can remain unresolved. PC zero preserves the simulator's unknown-owner rule for training. Downstream cache misses share the normal memory reservation path. Limited memory bandwidth delays service and a full issue window with no load/store slot drops the queued request. [Candidate and queue](../../../cbp2025/lib/bfetch.h) · [Issue window](../../../cbp2025/lib/uarchsim.cc) · [Cache outcomes](../../../cbp2025/lib/cache.cc)

**Hardware detail.** One engine shares one phase across all PCs and all primary and spatial candidates. For a hardwired interval of 64, phase starts at zero, increments only on a blocked opportunity, and emits a grant on the transition from 63 to zero. The hardware drawing uses the equivalent pre-increment terminal test. The simulator compares the incremented phase to the configured period and wraps explicitly. The current generation order breaks same-cycle ties. A parallel implementation must produce the same ordered grants, including when a group spans a period boundary. Queue and cache probe-origin bits distinguish measured outcomes. The existing PC path suffices for confidence training. [Hardware analysis](../hardware.md) · [Simulator implementation](../../../cbp2025/lib/bfetch.h)

**Timing.** For a visited block at one-based depth D and lookahead width W, `F = decode_cycle + floor((D − 1) / W)`. The model reads the youngest available ARF write at F+1 and stamps the generated candidate F+2. The WaveDrom lanes describe these events for one block. Actual L1D issue can occur from generation through generation+32 inclusive, subject to the existing drain interval and lane schedule. A useful or unused signal is event-driven. A fixed number of cycles from issue to feedback cannot be inferred. The simulator handles the walk in a host function with cycle annotations and consumes L1D feedback at the existing drain hook. The diagram expresses those modeled dependencies, without implying a synthesized filter latency. [BFetch::run_lookahead and BFetch::read_arf](../../../cbp2025/lib/bfetch.h) · [uarchsim_t::drain_prefetches](../../../cbp2025/lib/uarchsim.cc)

## Rebuild the diagrams

From the repository root, use Node.js 24 with npm. These tools serve documentation only. They can be installed in a temporary directory outside the project.

```bash
set -eu
figures="$PWD/docs/retry/diagrams"
tools_dir=$(mktemp -d)
npm install --prefix "$tools_dir" --no-audit --no-fund \
  mermaid@11.17.2 jsdom@26.1.0 beautiful-mermaid@1.1.3 wavedrom-cli@3.2.0
cp "$figures/render.mjs" "$tools_dir/"
node "$tools_dir/render.mjs" "$figures" "$tools_dir/svg"
"$tools_dir/node_modules/.bin/wavedrom-cli" -i "$figures/pipeline-timing.json" \
  -s "$tools_dir/svg/pipeline-timing.svg"
```

The check parses all five Mermaid sources using Mermaid, renders each with a Node SVG renderer, and compiles the timing source with WaveDrom. The tested environment used Node.js 24.22.3. The overview, hardware and timing renders are retained beside their source for slides. On this machine the browser-based Mermaid CLI could not navigate to its packaged local HTML. The commands above exercise the sources without that browser dependency.
