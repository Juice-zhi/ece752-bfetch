# RUNLTS provenance and integration boundary

RUNLTS remains a required research deliverable. The current architectural campaign has no eligible RUNLTS binary. The three source identities below support different questions.

| Identity | Available evidence | Permitted interpretation |
|---|---|---|
| Team-modified RUNLTS | Frozen v1–v5 ELF digests and allocation-sensitive counterexamples. Exact custom source, compiler inputs and walk implementation unavailable. | Historical diagnostics only. Public releases cannot authenticate these builds. [Frozen evidence](../predictors/runlts-frozen.md) |
| CBP2025 competition submission | Koizumi et al., workshop code link, Drive file ID `1VcjlfeyKgEqgwvUhXWGCeT4Nul8oGlkO`, filename `submission_44-Koizumi.zip`. Official link resolves to that filename. A secondary manifest reports ZIP SHA-256 `357e152fc7ef890c423ff1e1397d971d17660abeb9010533cd68002eb7c5c5f2`. Task 3B independently hashed the predictor, header, driver and paper from separate sources. | Private workshop reference and previously tested instance-owned reset candidate. No public redistribution grant established for this submission. The driver has its own ARM notice. [Member hashes, rights and reset tests](../predictors/runlts-public/README.md) · [Organizer's program](https://ericrotenberg.wordpress.ncsu.edu/cbp2025-workshop-program/) |
| ISCA 2026 author artifact | Version DOI `10.5281/zenodo.19453059`, April 7, 2026, `0.0.0-under-review`, file `ISCA_2026_Artifact_RUNLTS.tar.gz`, 16.4 MB, publisher MD5 `285f3f9037ba376a8ec9f1afb7201e8b`. Authors' lab links concept DOI `10.5281/zenodo.19453058`. The specified version and advertised archive are publicly listed. Direct archive/API retrieval on this compute host returned HTTP 403. | Promising separately identified source for a new integrated adapter. The paper identifies RUNLTS-Log as the competition algorithm and also describes RUNLTS-Seq and a no-RBias arm. Its published appendix covers a pinned CBP integration and a separate gem5 reference. The version-specific archive contents and their equivalence to workshop bytes still need local measurement. [Versioned deposit](https://zenodo.org/records/19453059) · [Authors' listing](https://www.rsg.ci.i.u-tokyo.ac.jp/lab/en/papers/2026/) · [Paper, artifact appendix](https://www.rsg.ci.i.u-tokyo.ac.jp/members/shioya/pdfs/Koizumi-ISCA%2726.pdf#page=15) |

The ISCA authors license their RUNLTS code under BSD-3-Clause-Clear. Retain the copyright notice, conditions and disclaimer in source, reproduce them in binary distribution materials, and respect the non-endorsement clause. The license grants no patent rights. Inspect member-level notices for CBP, gem5 and any comparison predictors before distributing derived material. Public access to the workshop ZIP or a mirror does not extend these later permissions to the earlier release. [License text](https://spdx.org/licenses/BSD-3-Clause-Clear.html) · [Authors' artifact terms](https://www.rsg.ci.i.u-tokyo.ac.jp/members/shioya/pdfs/Koizumi-ISCA%2726.pdf#page=15)

## Dedicated implementation task

On a host with access, acquire only the named software archive to private scratch. The author's full workflow downloads the evaluation corpus. Use the standalone CBP build on the bundled samples for adapter qualification. Inspect licenses and compute SHA-256s before selecting any files for integration.

```bash
set -euo pipefail
artifact=$(mktemp -d)
cd "$artifact"
name=ISCA_2026_Artifact_RUNLTS.tar.gz
curl --fail --location --retry 2 -o "$name" "https://zenodo.org/records/19453059/files/$name"
echo "285f3f9037ba376a8ec9f1afb7201e8b  $name" | md5sum -c -
sha256sum "$name" > archive.sha256
tar -tzf "$name" > archive-members.txt
```

1. Inventory member digests, license headers, release configuration, upstream CBP revision and compiler commands. Diff the ISCA Log CBP driver and predictor with the three hashed workshop members. Record the choice of reference release. Distinguish cold-reset fixes, wrapper changes and algorithm changes.
2. Reproduce the private standalone cold and repeated-reset, register-tag/age and allocation tests from Task 3B against the selected reference. The workshop candidate repaired the reset of `NewlyDecay`, forward-path and call histories, global learned state and bank lifetimes. Its reset evidence transfers only to the hashed input. Check different allocators, optimized and unoptimized compilers, Memcheck origins, ASan/UBSan and leak detection. Require two independent live predictors plus two successive resets to match the declared epoch semantics. [Reproduction](../predictors/runlts-public/README.md)
3. Port architectural fetch/resolve by dynamic instruction and piece identity. Capture the register digests, validity, prediction indices and selection metadata actually used at fetch. Bind delayed updates to that record, dispose it once, and honor the selected history/learning visibility. Perfect-penalty mode must still perform lookup and training. Advance register ages on the explicitly chosen clock. The workshop program ages only destination-bearing decodes, whereas its paper describes all decoded instructions. Define multi-piece behavior, stale writeback tags, and same-cycle read/write priorities. Count misses under each declared policy.
4. Copy a walk-private history, register snapshot, scratch and random stream. Exercise lookup, architectural branch/producer activity, private push and replacement/cancellation across modeled cycles. Preserve architectural state in oracle-shadow off/on comparisons with matched real requests. Collect per-lookup producer, validity, age and digest logs. A right-path-only trace provides no stream of genuine wrong-path register completions for Seq-RBias. Distinguish that limitation from gem5 or an explicitly declared wrong-path model.
5. Verify the independently switchable projection consumers and address-generation semantics below, then bind the verified RUNLTS ELF, source, policy tuple, input hashes and evidence to a new reviewed build entry. Until these tests pass it has no executable production row. The exact team binary can remain a separately cited historical comparator.

## Shared register projection

The public boundary accepts a walk ID, block PC, depth, modeled read cycle and register. Results carry value, source producer sequence, origin (completed write or causal projection) and availability cycle. An absent result means no value is available. A future-dated result is an implementation error. The provider must implement writeback/producer-tag ordering, model computation latency and prevent wrong-path training from leaking through aliases. A reported timestamp cannot certify that an implementation's inputs were causal. A later provider needs explicit tests with changed future trace values and identical observed prefixes. [Interface](../../cbp2025/lib/projected_registers.h)

Both consumers may borrow the same read-only provider. Walk IDs are local to a B-Fetch configuration epoch. The system that owns a provider must start a fresh epoch or clear its predictions when the simulator is reset or reconfigured; reuse of walk ID one must never retrieve the preceding process or epoch's projections. Each address lookup must retain its walk identifier and predicted block context until its own lookup cycle, even if the engine starts a new walk. RBias digests full values locally. Address generation uses the full value and the matching learned load offset. Existing B-Fetch MHT entries learn address offsets against lagging decode ARF snapshots and a per-block loop delta. Simply replacing the base by a projected future value risks counting displacement twice. A projection-based address arm requires a matched training base, explicit fallback on misses, provenance on the resulting candidate and a directed loop test with a known address series. MHT extrapolation alone does not implement a general register predictor.

| Future experiment arm | RUNLTS/RBias input | B-Fetch input |
|---|---|---|
| Baseline | Normal observed digest validity/age contract | Current ARF/learned transform |
| Branch only | Causally projected digest | Current ARF/learned transform |
| Address only | Normal observed digest | Causally projected base and matched transform |
| Both | Same projected source | Same projected source |

Cross these switches first on a fixed bundled pair using one build. Record hardware read/write traffic, fallback and stale/unavailable counts, source age, branch misses, queue outcomes and paired cycles. Oracle direction and oracle future-register overrides are separate diagnostics. The realization API has no input for future truth. Score oracle register freshness only in a disposable private observer and require unchanged real candidates, predictor state, issue stream and cycles. The present checks exercise the value interface's availability guard and independently disabled consumers. A concrete producer, trained transformation and validated adapter remain work for the dedicated task.

**Update, December 12, 2026.** Pull request 2 added the producer and the address consumer, and `-K projected_rbias` now connects the RUNLTS consumer. The three projected arms ran on all 105 traces with one build. The baseline is `bf_runlts` of the corrected study, which the same build reproduces on four traces. [rbias_projection.md](../../docs/rbias_projection.md) has the branch misses by depth, the share of reads without a value, the age of the values the core holds, and the speed. Queue outcomes are in the logs under `results/rbias`. Projector write traffic and the age of each projected value are not recorded. [Test](tests/projected_rbias.cc)

```bash
g++ -std=c++17 -Wall -Wextra -Werror -pedantic -Icbp2025/lib \
    remediation/integration/tests/projected_registers.cc -o /tmp/test-projected-registers
/tmp/test-projected-registers
```

The linked B-Fetch component fixture seeds one learned load and holds the fake branch consumer's vote constant. It tests all four input combinations through branch decode at cycle 10, real address generation at 11 after the walk ends, and issue at 12. The branch stub observes 0x4000 only when its input is enabled. The issued address is 0x2080 with the ordinary ARF base and 0x4080 with the projected base. Changing the register input affects only its selected consumer in this test. A trace annotation containing 0xbad is unavailable to either real consumer. This fixture supplies a synthetic producer and a fixed zero loop displacement. Source hashes bind the checked component. [Test](tests/projected_consumers.cc) · [Receipt](evidence/component/projected-consumers.txt)

~~~bash
g++ -std=c++17 -O1 -g1 -fno-access-control -fsanitize=address,undefined \
    -fno-sanitize-recover=all -Icbp2025/lib remediation/integration/tests/projected_consumers.cc \
    -o /tmp/projected-consumers
/tmp/projected-consumers
~~~
