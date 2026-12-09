# Historical comparators

`compare_lineage.py` exports three immutable source trees into separate empty directories and builds only the TAGE-linked `cbp` target. Supply the integrated full SHA to replay a particular experiment. The script requires all four Task 3 revisions among that commit's ancestors. Historical builds produce a separate diagnostic evidence format and have no path into the executable campaign manifest. [Source reconstruction](../../forensic/lineage/README.md) · [Comparison driver](compare_lineage.py)

| Model | Source | Coverage |
|---|---|---|
| Pristine CBP2025 | `ramisheikh/cbp2025@607496629452740887dc1b90a46834cc90dda1e0` | Stock TAGE + default stride and directed ALU controls. The CLI always enables stride at default settings and offers no disable flag. |
| Original project | `Aidan-Liaw/ece752-bfetch@9dd961f14ff42f6145f684d0d5489df379c98d49` | First imported B-Fetch tree. No-prefetch and default stride. Its source equals the simulator subtree of the later 1700180 baseline. |
| Integrated | Exact assigned-branch commit supplied to runner | Same inputs, named controls and complete output. Use the native campaign path for measured-region paired comparisons. |

From the project root, a bare upstream clone supplies objects only. All workloads come from the pinned project Git blobs or the original forensic trace generator.

```bash
set -euo pipefail
s=$(mktemp -d)
git clone --bare https://github.com/ramisheikh/cbp2025.git "$s/cbp.git"
revision=$(git rev-parse HEAD)
python3 remediation/integration/compare_lineage.py --upstream "$s/cbp.git" \
    --integrated "$revision" --integrated-disambiguation ideal_disjoint --output "$s/lineage.json.gz"
python3 remediation/integration/tests/forensic_scheduler.py
```

The command above selects the continuity oracle in the integrated model and checks its effective policy line. Use the conservative argument for a separate sensitivity. The old binaries have their own historical policy. With no policy argument, the driver reproduces the pinned legacy CLI default. Each record includes source tree, compiler, build output, actual ELF digest, compressed and decoded trace digests, argv, exit status, instruction count and full diagnostic stdout/stderr. A completed run requires the expected retirement count and EOF. The bundled modes use modeled core penalties, a cold start and the legacy total through EOF. The four synthetic chains have no memory references. Comparisons include register-slot permutations and a dependency-free negative control on the same model. A changed total across revisions cannot assign a cycle effect to one change. Fetch, memory and training contracts vary by revision.

## Direct controls

At both historical revisions, pristine rebuilds gave 338,411 INT and 192,691 FP cycles with stride. On the import, disabling stride gave 368,526 and 196,936 cycles. Thirty-two slow ALU instructions with a RAW dependence in slot A needed 138 cycles. Moving the dependence to B or C while placing the zero register in A collapsed execution to 15 cycles. An independent 32-instruction one-cycle-operation control took 12. These are measured cold-to-EOF local observations. [Commands, inputs and process output](evidence/historical-lineage.json.gz) · [Original operand dossier](../../forensic/operands/README.md)

The unchanged forensic scheduler program accepted 16 cycle-333 reservations in the original eight-lane code and eight in the integrated calendar. Advancing its base to 521 freed cycle 776 prematurely in the original. The integrated calendar correctly returned 777 as the next available cycle. The 2,048 no-growth checks passed in both arms. [Direct fresh witness output](evidence/forensic-scheduler.txt)

At final simulator revision 14b7ada58bd18cd1eb2dd4b59e6a0bf75218952a, clean builds for the two integrated controls independently produced executable SHA-256 4d0083fe5ac2a79c8769a2b0d7f9def73158ff133ddb91e49c2f8b045627e46f. Both used simulator subtree b5520a258b498e820871eb8b5a835b70290ac4e4. Using identical full trace inputs, realistic conditional penalties and resolved-prefix core history gave these measurements.

| Bundled sample and prefetcher | Pristine CBP2025 | Original project | Integrated ideal disjoint | Integrated conservative |
|---|---:|---:|---:|---:|
| INT, stride | 338,411 | 338,411 | 340,587 | 593,263 |
| INT, none | unavailable in CLI | 368,526 | 374,183 | 652,425 |
| FP, stride | 192,691 | 192,691 | 204,089 | 457,235 |
| FP, none | unavailable in CLI | 196,936 | 207,687 | 460,386 |

These runs disable B-Fetch and compare absolute timing. The old disambiguation implementation also incorporated different store-allocation timing, scheduler and cache chronology. A numerical gap to pristine CBP cannot be assigned to one fix. Within the integrated executable, changing just disambiguation measurably changes both bundles even with both prefetchers disabled. The slow ALU chains without memory references stay at 138/138/138 cycles and the independent control stays at 12 across both integrated policies. [Final ideal-disjoint reports](evidence/component/final-ideal_disjoint.json.gz) · [Final conservative reports](evidence/component/final-conservative.json.gz)

The preceding native checkpoint 4ee7d2038ff7bd11155626c90ead6daa980652eb produced 224,953 ideal-disjoint FP cycles with both prefetchers disabled. The final vector repair allows sibling micro-ops to consume the same incoming register version and makes subsequent consumers wait for all relevant result pieces. In the directed read-modify-write test both siblings can issue together. FP includes 161,898 nonzero vector high results. After the repair that same no-prefetch run takes 207,687 cycles. Wrong-path cycles move from 92,980 to 81,313, conditional misses from 1,995 to 1,965, and the L1 demand pending merges from 1,029 to 994. The counter changes show downstream effects of different operand timing; they overlap and cannot be summed as independent cycle savings. The INT controls have matching cycles at both revisions. [Before, ideal](evidence/component/ideal-lineage.json.gz) · [Before, conservative](evidence/component/native-boundaries.json.gz) · [Independent input survey](evidence/vector-survey.json) · [Final per-piece execution records](evidence/vector-final.json.gz)
