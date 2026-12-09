# Integrated simulator and pilot readiness

The assigned branch preserves all four input histories. Its release simulator source is `87cf77515f15b5d6e60233d688e534cb81ee90fc`, with verified static Linux x86-64 ELF SHA-256 `a5892f22f6acf44c59758af98170c5c03c84fe29eb99786e59656264ca74244a`. Subsequent commits publish verification and protocols. Use the source pin when building the candidate. [Inputs and exact overlaps](inputs.md) · [Merge decisions](decisions.md) · [Reproduction](reproduce.md)

The simulator is qualified for local architectural comparisons **under the specified model** with TAGE-SC-L, tournament and oracle lookahead. The next executable site task is a two-run transport smoke. An architectural pilot also requires validated campus transport, site resource measurements, a locked trace inventory and independent approval of the exact build and scope. The executable production registry is empty.

## What changed

* The CPU, cache hierarchy and feedback filter share a chronological event order. Register sources bind the preceding architectural version, including all contributing split pieces. The independent A/B/C dependency witness takes 138 cycles in each slot. The original B and C cases took 15. A mixed SIMD result could previously release a consumer at cycle 13 while another required piece returned at 63. [Architecture](architecture.md) · [Counterexample matrix](verification-matrix.md)
* The core trains prediction tables at execute, publishes resolved history in branch order by default, and retires in program order. Each walk owns its histories, lookup state and RNG while reading trained tables at its current modeled cycle. It never overwrites intervening architectural activity. B-Fetch branch-table learning has its own selected publication point. [Predictor contract and asynchronous witnesses](predictors.md)
* The primary idealized disambiguator answers one older-store overlap question. It never grants access to store data before availability. Conservative disambiguation supplies the sensitivity control. Encoded direction, actual successor, branch oracle traversal and suppressed redirect penalties have separate roles. [Disambiguation and sensitivity](memory-disambiguation.md)
* The native manifest reader verifies the running image, hashes the opened trace again while decoding, and validates the instantiated configuration. Reports count decoded and retired macroinstructions independently, including split operations, and census probe ownership at both measurement boundaries. [Native interface](native-interface.md) · [Measurement and event recount](measurement.md) · [Versioned contract](../campaign/report-contract.md)
* Historical implementations remain available through revision-pinned diagnostics. Their receipts cannot authorize production collection. The public CBP2025 RUNLTS release, separate ISCA artifact and missing team adapter have distinct source and licensing records. [Historical comparator](historical-comparison.md) · [RUNLTS and projected-register plan](runlts.md)

## Decisions by intended use

| Component or use | Decision | Evidence or outstanding condition |
| --- | --- | --- |
| Shared simulator | Go under documented timing and resource abstractions | Chronological cache/lanes, byte forwarding, vector dependencies, probe ownership, EOF and intervention tests |
| TAGE-SC-L architectural core | Go for supported legacy and campaign configurations | Reset, dynamic checkpoint, execution replay, history publication, correct-path abstraction restrictions, charged and suppressed redirect controls |
| TAGE-SC-L lookahead | Go with resolved-prefix core history | Private walk/RNG, real intervening activity, exact-ELF shadow invariance |
| Tournament lookahead | Go | Private aliased local histories, fetch-time votes, delayed training, full-trace controls |
| Oracle lookahead | Go as a path oracle | Actual direction and successor, EOF and observation isolation; still traverses learned memory associations |
| RUNLTS | No-go for performance runs; required follow-on | No team source or verified replacement adapter. Test public reset and shared projected-value architecture independently |
| Native report v2 | Go for the verified Linux ELF | Negative CLI and input tests, component readback mutation, independent warmed event recount and full-trace reports |
| Local orchestration | Go | Strict acceptance, matched repeats, retries/restart, independent raw results, eligible-family scope |
| CAE/CHTC transport smoke | Go to execute the pinned smoke | Offline submit expansion and worker replay passed. Actual campus transport, permissions and resources still require site evidence |
| CAE/CHTC architectural pilot | **No-go today** | Complete the smoke, profile, enroll authorized traces and approve exact candidate and eight pilot rows |
| Full production | **No-go today** | Complete the eight-run pilot and review it before authorizing 840 primary rows. RUNLTS is a separate validation and research milestone |

Run the [site checklist](pilot.md) in order. The [paired results and presentation summary](summary.md) report observations on the two bundled traces. Production estimands, the 105-trace roster, the fixed 16 and its 89-trace complement remain predeclared. [Experimental protocol](campaign.md)

## Remaining limitations

The machine is trace-driven and executes a correct-path instruction stream. It idealizes store disambiguation, indirect prediction, miss-buffer and several same-cycle port capacities. Its B-Fetch adaptation learns memory associations at commit, has no physical implementation cost model and does not implement a general projected register-value predictor. The trace omits some lane and instruction semantics; supported SIMD cracking uses the supplied result values and conservative whole-register readiness. Origin-first feedback can reward a store or forwarded load, and LLC effects can change time without a positive L1 probe outcome. None of these observations determines area, frequency, energy or population speedup. The two sample traces also leave campus scaling and historical run provenance unresolved. [Architecture](architecture.md) · [Vector accounting](memory-disambiguation.md) · [Forensic limits](../../forensic/limits.md)
