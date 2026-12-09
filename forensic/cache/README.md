# Cache execution, ownership and feedback

The default CBP simulator processes requests out of architectural time order. In the original INT and FP samples, later host calls can hit tags whose originating requests have yet to happen at their modeled cycle. Both samples also exercise a discrepancy between the documented store search at commit and the actual search at execution. Replacing just that timestamp changes the reference predictor's full-sample conditional misprediction count in both directions across these two inputs. Neither a contest score nor a ranking can be recovered from these samples.

| Record | Severity and attribution | Evidence |
|---|---|---|
| C1. Tag installation and ownership ordered by host calls | High for timing and online feedback; inherited approximation, observable before B-Fetch | [Default CBP reachability, interface controls, exact history](upstream.md) |
| C2. Store search timestamp contradicts the reported memory configuration | High for interpretation of core timing; inherited from publicly available CVP | [Contract, one-statement test, two samples](stores.md) |
| C3. Future cache outcomes change the B-Fetch gate | High for B-Fetch timing; integration visible at earliest project import | [Complete instruction, gate, issue and return path](feedback.md) |
| C4. Prefetch-at-LRU evicts despite empty ways | Medium, project-only insertion policy | [Victim, cold controls and closed-loop sign change](integration.md) |
| C5. Usefulness, ownership and EOF | Medium, interpretation and reporting boundaries | [Load, store, forwarding and pending-delivery controls](integration.md) |
| C6. Finite memory bandwidth | Medium for bandwidth claims, project-only aligned-bucket model | [Rate, block size and scope](integration.md) |
| C7. Uninitialized prefetch counters and cache destructor leak | Medium for old reports, low for one-shot host allocation | [Earliest public source boundary, heap-fill and LSan diagnostics](upstream.md) |

The dossiers label observations, derivations and remaining gaps. The source copies descend from the cited CVP and CBP distributions; their cache files carry the 2019 NCSU three-condition redistribution notice. [All parent and source object identities](evidence/lineage.txt) · [Statement-level diagnostic annotations](annotated-diffs.md) · [Consecutive byte-level cache source diffs](evidence/cache-history.diff) · [PNG-independent editable/vector figures](figures/)

## Reproduce

Use a fresh scratch directory with a few GiB available, the project Git history and its bundled samples, Bash, GCC/G++, GNU make, GNU patch, git, Python 3.10+ and the zlib development headers. Running the official training-results parser additionally requires pandas and NumPy. Observed environment used g++ 14.2. Commands below run from the forensic-provenance checkout root. Source selection in the scripts is pinned to full commits. Source editing and builds operate on scratch copies.

```bash
set -euo pipefail
d=$(mktemp -d)
f="$PWD/forensic/cache"
git clone -q https://github.com/ramisheikh/cbp2025.git "$d/cbp"
git clone -q https://github.com/eric-rotenberg/CVP.git "$d/cvp"
mkdir "$d/out"
bash "$f/lineage.sh" "$d/cbp" "$d/cvp" "$d/out" > "$d/out/lineage.txt"
bash "$f/components.sh" "$d/cbp" "$d/history" "$d/cvp" > "$d/out/components.txt"
bash "$f/diagnostics.sh" "$d/history" > "$d/out/diagnostics.txt" 2>&1
bash "$f/build.sh" "$d/cbp" "$d/build" > "$d/out/builds.txt"
python3 "$f/upstream.py" "$d/build" "$d/out"
python3 "$f/store.py" "$d/cbp" "$d/build" "$d/out"
python3 "$f/store-control.py" "$d/build" "$d/out"
python3 "$f/store-scoring.py" "$d/build" "$d/out"
python3 "$f/store-path.py" "$d/build" "$d/out"
python3 "$f/single-store.py" "$d/build" "$d/out"
python3 "$f/exposure.py" "$d/build" "$d/out"
python3 "$f/integrated.py" "$d/build" "$d/out"
python3 audit/cache/compare_replacement.py "$d/build/project-clean/cbp2025/cbp" \
    "$d/build/project-invalid/cbp2025/cbp" "$d/out/replacement"
python3 audit/cache/test_use_sources.py "$d/build/project-consumer/cbp2025/cbp" \
    "$d/build/project-clean/cbp2025/cbp" "$d/out/consumer-runs.jsonl.gz"
g++ -std=c++17 -O2 -Icbp2025/lib audit/cache/cache_cases.cc \
    cbp2025/lib/cache.cc cbp2025/lib/parameters.cc -o "$d/cases"
"$d/cases" | diff - "$f/evidence/ownership.txt"
```

The newly written component, upstream L1 observer, tag replay, store intervention and compact trace recorder are independent instruments. The compact test deliberately reuses the audit input and candidate fence to establish comparability. The replacement diagnostic and consumer test were rerun from the frozen audit. Under the clean default build, the upstream logging comparison requires identical stdout. Host-order tag replay requires every actual hit/miss to match. Execution of the revised directory contents can be checked against the SHA-256 receipts and the recorded counters. Uncompressed full default L1 streams are recreated in scratch. The evidence directory retains their digests and short raw excerpts, the full small synthetic streams, stdout and the compact results.

Figure regeneration uses the diagram dependencies documented by the project and takes an existing output directory. The Mermaid renderer parses every source before export; WaveDrom emits the timing figure. The recorded cycle axis labels refer to start-of-cycle boundaries.

```bash
mkdir "$d/figures"
bash "$f/figures/render.sh" /path/to/node_modules "$d/figures"
```

The default replay and intervention have deliberately different scopes. The replay holds the original request stream fixed and reorders L1 tag lookups. The store experiment passes a different timestamp inside the running simulator, allowing the subsequent request stream and predictor updates to change. Neither models a complete event-ordered hierarchy.

The figure readback used Chromium and Inkscape. The Inkscape check exposed a CSS-variable palette that some slide importers treated as black fills. The render script now writes literal colors, and the final Inkscape raster inspection covered all nine figures, including arrow direction, the sign of the 222→216 inversion and rank transitions. The cache event and replacement labels were checked against the retained compact trace and compiled component output. [Source notice for historical diff excerpts](evidence/NCSU-source-notice.txt)

The optional May 2018 CVP v5 historical binary check requires GNU ld on x86-64 Linux. To fetch only the small archive and source objects on demand, use a blob-filtered mirror clone. The script extracts named files to scratch and records hash and output evidence; the forensic tree redistributes neither the archive nor the historical predictor.

```bash
git clone --filter=blob:none --no-checkout https://github.com/rileytuttle/valuePrediction.git "$d/v5mirror"
python3 "$f/cvp-v5.py" "$d/v5mirror" "$d/v5" "$d/out"
```
