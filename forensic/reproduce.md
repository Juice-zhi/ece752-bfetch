# Reproduction guide

Use a full Git clone so the named historical objects are available. The commands below run at the project root on x86-64 Linux. They use Bash, Git, Python 3.12, GNU make, GCC/G++ with C++17 and zlib development headers. Historical disassembly, sanitizer and rendering steps have additional dependencies in their individual guides. Use a new scratch path for each build. No cluster, competition-scale run or production edit is required.

## Verify captured evidence, then execute independent witnesses

```bash
set -euo pipefail
sha256sum --quiet -c forensic/artifacts.sha256
python3 forensic/verify.py
python3 forensic/operands/check.py forensic/operands/raw
python3 forensic/predictor/verify.py
d=$(mktemp -d)
git clone -q https://github.com/ramisheikh/cbp2025.git "$d/cbp"
git clone -q https://github.com/eric-rotenberg/CVP.git "$d/cvp"
python3 forensic/lineage/compare.py "$d/cbp" --diff-dir "$d/diffs" > "$d/files.tsv"
cmp forensic/lineage/import-files.tsv "$d/files.tsv"
python3 forensic/scheduler/run_component.py "$d/cbp" "$PWD" "$d/cvp" > "$d/scheduler.jsonl"
bash forensic/crosscheck/grants.sh "$d/cbp" "$d/ledger"
python3 forensic/crosscheck/store-factor.py "$d/ledger" "$d/crossed" "$d/factor.json.gz"
bash forensic/operands/reproduce.sh "$d/operand-reproduction"
```

The first verifier reads retained evidence. The remaining execution steps build from Git objects. The scheduler component program applies original, single-repair and joint-repair arms and asserts the observed grant/alias behavior in each. The separate link-time observer checks whole stdout against a pristine executable before substituting an absolute-cycle model. The operand suite rebuilds nine binaries, checks historical chains, decodes legal instruction words and runs both original samples. A repeat of the packaged operand suite reproduced all 27 selected evidence files including ELF identifiers. [Component code](scheduler/run_component.py) · [Second operand run](operands/raw/second-run.txt) · [Factorial results](crosscheck/README.md)

| Additional experiment | Exact commands, dependencies and expected evidence |
|---|---|
| Pristine upstream release, historical README, reported 50% window and parser | [Upstream guide](upstream/README.md) |
| Resource ring, physical slot evidence and backwards slicing of the two branches | [Scheduler suite](scheduler/README.md) |
| Cache event streams, circular time order, store contract, feedback, replacement and v5 archive | [Cache suite](cache/README.md) |
| Original/integrated predictor, poison controls, shared RNG, ARF and delayed truth, secondary RUNLTS | [Predictor suite](predictor/README.md) |
| Historical clean project builds, CLI limits, group phase, occupied history, signed address, provenance fault | [Integration suite](integration/README.md) |
| Frozen ELF provenance, archive reconstruction, batch replay, static worker and paired crossover | [Experimental suite](experiments/reproduce.md) |
| Recreate native Mermaid/WaveDrom and presentation assets | [Technical presentation](figures/README.md) |

The underlying raw reports include instruction and cycle counts, configuration, numerator/denominator, trace hashes and executable IDs to the extent those were available. New controlled executions used the documented toolchain, full bundled input or named synthetic program, and no explicit seed option unless the intervention states one. Fields for unavailable historical identities remain unknown. A compiler or path change can alter ELF SHA-256. Compare application output and causal events, and separately record the replacement build identity.

No diagnostic-only branch, patched binary or external predictor source is needed to read the report. Patches apply against their individual pinned bases in scratch. The project audit is preserved at the parent commit. [Audit verification and prior raw evidence](../audit/verification/README.md)
