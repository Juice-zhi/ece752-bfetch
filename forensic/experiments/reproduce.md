# Reproducing the experimental evidence

Use an x86-64 Linux checkout of the forensic branch. All historical input paths below refer to the immutable audit tree. GNU make/g++, zlib development headers, binutils, bash and Python 3 suffice for the numerical and ELF studies. The archived executable builds contain no Git links to authenticated per-job source and flags. No trace redistribution, corpus download, scheduler access or upstream write is required.

```bash
set -eu
F=forensic/experiments
out=$(mktemp -d)
git diff --exit-code 0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb -- results bin audit scripts cbp2025
python3 "$F/archive_study.py" "$out" > "$out/analysis.txt"
python3 "$F/inventory.py" "$out"
python3 "$F/denominators.py" > "$out/denominators.txt"
python3 "$F/driver_control.py" > "$out/driver-control.txt"
python3 "$F/shadow_reader.py" > "$out/shadow-reader.txt"
python3 audit/method/archive.py > "$out/archive-replay.txt"
python3 audit/method/check_gates.py > "$out/gate-replay.txt"
python3 audit/method/frozen_crossover.py "$out/frozen.jsonl.gz" > "$out/frozen.csv"
for name in analysis.txt bandwidth.csv oracle-windows.csv inputs.csv shadow-coverage.csv \
            coverage.csv binaries.csv denominators.txt driver-control.txt shadow-reader.txt \
            archive-replay.txt gate-replay.txt frozen.csv; do cmp "$F/$name" "$out/$name"; done
git check-ignore -v results/shadow_v5/runlts/infra/infra_8_trace.log
git log --format='%H %P %s' --follow -- scripts/run_main.sh
git log --format='%H %P %s' -S'retry = dict(re.findall' -- scripts/parse_logs.py
git log --format='%H %P %s' --follow -- bin/cbp_runlts_v5
```

The first five columns after each oracle cohort name in analysis.txt give exact-cycle full-run p0/no-prefetch, p64/no-prefetch, p64/p0, final-epoch p64/p0 and full-run p64/stride percentage gains in that order. Source report hashes cover every log opened by the new primary selection/window/bandwidth/v5 shadow reader. The public reference CSV carries instruction counts and sizes. They cannot authenticate the original compressed trace bytes.

```bash
git clone https://github.com/ramisheikh/cbp2025 "$out/upstream"
git -C "$out/upstream" log --format='%H %P %s' -- Makefile
bash "$F/relink.sh" "$out/upstream" 7c98b2db91c5085d581a7ad5f6f640591c3491d8
bash "$F/relink.sh" "$out/upstream" 607496629452740887dc1b90a46834cc90dda1e0
bash "$F/relink.sh" . 131fb6204a4ab1305c928ee29dc9df294fe3e66d
```

At 7c98b2d the root Makefile expects two contestant source files at top level. The witness copies the same-revision sample .cc/.h pair into its disposable build directory. Later revisions use the existing top-level files. The original unadapted attempt reported a missing my_cond_branch_predictor.h and no rule to build my_cond_branch_predictor.o. Expect the clean and incremental ELFs to match with changed archive hashes, then a different ELF and the diagnostic message after relink. Absolute hashes can depend on the toolchain. [Upstream original files](https://github.com/ramisheikh/cbp2025/tree/7c98b2db91c5085d581a7ad5f6f640591c3491d8/sample_branch_predictor)

For the public CVP predecessors, the 2018 mirror test uses the distributed archive and the recorded Makefile, links with `-no-pie` for the old x86-64 object format, and changes only a help string in a private copy of the archive. The original infrastructure translation units are unavailable there. The 2019 CVP Makefile treats the library build as a separate command, and this witness explicitly runs it first and orders `-lcvp -lz` for current GNU linkers. CVP2 builds via its recursive submake. The 2019 and 2020 witnesses change a library source string and use the distributed example predictor with no trace input.

```bash
git clone https://github.com/eric-rotenberg/CVP "$out/cvp-source"
git clone https://github.com/rileytuttle/valuePrediction "$out/cvp-mirror"
bash "$F/relink_distribution.sh" "$out/cvp-mirror"
bash "$F/relink_cvp.sh" "$out/cvp-source" d4cab874081139cf49a1862f59bd7610658bda55
bash "$F/relink_cvp.sh" "$out/cvp-source" eaa83ef341f1f0de1954bbd68761cd9877513b9b
```

The following optional offline transfer check additionally requires static development libraries and `htcondor==24.0.24` in a Python environment. Set CONDOR_PY to that interpreter.

```bash
mkdir "$out/src"
git archive 131fb6204a4ab1305c928ee29dc9df294fe3e66d cbp2025 | tar -x -C "$out/src"
make -C "$out/src/cbp2025" -j2 cbp
(cd "$out/src/cbp2025" && g++ -static -o "$out/cbp-static" \
   cond_branch_predictor_interface.o my_cond_branch_predictor.o lib/libcbp.a -lz)
CONDOR_CONFIG=/dev/null "$CONDOR_PY" audit/method/pilot.py "$out/cbp-static" "$out/worker-raw"
```

The transfers and ad expansion are local. The preserved records include the static binary SHA, trace SHA and four raw compressed streams. Versions on the recording host were GNU g++ 14.2.0, GNU make 4.4.1, Python 3.12.14, and HTCondor 24.0.24. Frozen ELF compiler comments explicitly name the older compiler used in at least part of each frozen binary.

## Figures

Mermaid sources are selection.mmd and acceptance.mmd. Render with the existing repository renderer and the dependency versions named in docs/retry/diagrams/README.md. The postprocessor resolves theme colors to literal SVG color attributes for slide import. The archive figure uses matplotlib 3.10.8 with the vector backend. The actual SVGs were rasterized using Inkscape and visually inspected. In the first proof, CSS-variable colors rendered black in Inkscape and one source-lineage layout had overlapping paths. The published SVGs include resolved colors and a simpler population diagram. The graphics describe aggregation and host control flow. They introduce no modeled pipeline stages or inferred cycle events.

```bash
# MERMAID_MODULES names the node_modules built with the pinned renderer dependencies.
cp docs/retry/diagrams/render.mjs "$out/"
ln -s "$(realpath "$MERMAID_MODULES")" "$out/node_modules"
node "$out/render.mjs" "$F" "$out"
python3 "$F/presentation_colors.py" "$out"
MPLCONFIGDIR="$out/mpl" python3 "$F/figures.py" "$out"
for name in selection acceptance archive-questions; do
  inkscape --export-background=white --export-width=1200 "$out/$name.svg" -o "$out/$name.png"
done
```
