# Reading and rebuilding the figures

The ownership diagram follows the conditional TAGE configuration included by the project adapter. It groups the local histories, path history and SC history with the active and private history objects. Arrows show the owners involved in a transition. The tables are live across calls. Only the architectural training path writes them. [State-by-state specification](../tage.md)

The core sequence illustrates an accepted conditional branch. A missing target, low confidence, exhausted depth or missing BrTC entry can end a walk. An unconditional bypasses the conditional lookup. The shadow sequence illustrates oracle mode with scoring. The register-write message applies only in mode 2 after a block was crossed. Only conditional branches are scored. A BrTC hit is required before a continuation push. Every new walk begins from a fresh copy. [Caller source](https://github.com/Aidan-Liaw/ece752-bfetch/blob/44022f31e499a1207d45629e25128a49e902f032/cbp2025/lib/bfetch.h#L670) · [Recorded spy messages](../evidence/tournament/native.txt)

The timing table reads the two sets of hook records for a single dynamic branch in the phased loop. It gives host order and the model-provided stamp. The last row is sampled after training. Other instructions can run between callbacks. In particular, the change between nonadjacent observations does not measure this branch's isolated contribution to RNG state. [Captured values](../evidence/review/callback-timing.txt)

Run these commands from the repository root. For the callback recorder, first create the two disposable instrumented stages using the build commands in the integration report.

```bash
p=remediation/predictors
d=$(mktemp -d)
npm install --prefix "$d" --no-audit --no-fund mermaid@11.17.2 jsdom@26.1.0 beautiful-mermaid@1.1.3
cp docs/retry/diagrams/render.mjs "$d"
python3 "$p/figures/render.py" "$d"
for name in tournament tage-recovery; do
    dot -Tsvg "$p/figures/$name.dot" -o "$p/figures/$name.svg"
done
python3 "$p/tests/callback_timing.py" "$s/base" "$s/candidate" "$d/callback" "$p/evidence/review/callback-timing.txt"
MPLCONFIGDIR="$d/mpl" python3 "$p/figures/timing.py"
python3 "$p/figures/briefing.py"
inkscape -w 920 "$p/figures/timing.svg" --export-filename="$d/timing.png"
```

The two-slide PDF uses ReportLab with embedded fonts. Its tables use the retained measurements. Both rendered pages were inspected. The Mermaid sources were parsed with Mermaid and rendered using the repository's SVG renderer. Literal colors allow slide importers to display nodes and lines. Raster inspection covered the ownership chart, both sequences, timing table and recovery illustrations. The tournament and loop figures were compared with the recorded generation timestamps and loop-entry transitions. [Tournament transitions](../evidence/tournament/native.txt) · [Loop recovery records](../evidence/tage-contract/gcc.txt) · [RUNLTS figure and validation](../runlts-frozen.md)
