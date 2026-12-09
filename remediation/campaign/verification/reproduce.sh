#!/usr/bin/env bash
# Offline end-to-end reproduction. No network, site credentials, or scheduler.
set -euo pipefail
if [[ $# != 1 ]]; then
    echo 'Usage: CONDOR_PY=/path/to/bindings/python bash reproduce.sh NEW_OUTPUT_DIR' >&2
    exit 2
fi
repo=$(git -C "$(dirname "$0")" rev-parse --show-toplevel)
c=$repo/remediation/campaign
py=${PYTHON:-python3}
condor_py=${CONDOR_PY:-/workspace/.venvs/bfetch-htcondor/bin/python}
export CONDOR_CONFIG=/dev/null
root=$(realpath -m "$1")
case "$root/" in "$repo/"*) echo 'Choose a new evidence directory outside the checkout' >&2; exit 2;; esac
mkdir "$root"
cd "$repo"
test -z "$(git status --porcelain)" || { echo 'Use a clean checkout to record a reproducible source revision' >&2; exit 2; }
export MPLCONFIGDIR="$root/mpl-cache" XDG_CACHE_HOME="$root/cache"
"$condor_py" -c 'import htcondor, classad; print(htcondor.version())'
"$py" -c 'import matplotlib; print("matplotlib",matplotlib.__version__)'
git rev-parse HEAD > "$root/framework.commit"
# Run the actual entry-point tests with the appropriate interpreter. Missing
# bindings are fatal above, so a silently skipped Condor suite cannot pass.
(
    for test in "$c"/tests/test_*.py "$c/deployment/test_profile.py"; do
        interpreter=$py
        if [[ ${test##*/} == test_condor.py ]]; then interpreter=$condor_py; fi
        "$interpreter" -m unittest discover -s "$(dirname "$test")" -p "${test##*/}" -v
    done
) > "$root/tests.log" 2>&1
"$py" "$c/manifest.py" demo --assets "$root/assets" --out "$root/plan.json" > "$root/matrix.txt"
read -r campaign_id _ < "$root/matrix.txt"
"$py" "$c/manifest.py" check "$root/plan.json" --expect-id "$campaign_id"
bash scripts/run_main.sh "$root/plan.json" "$root/local" --assets "$root/assets" --workers 2 --timeout 120 > "$root/local-run.json"
"$py" "$c/runner.py" status "$root/plan.json" "$root/local" --assets "$root/assets" > "$root/local-status.json"
"$py" "$c/condor.py" prepare "$root/plan.json" "$root/assets" "$root/stage" --group-size 4 --memory-mib 256 --disk-mib 128 --timeout 120
"$condor_py" "$c/condor.py" expand "$root/stage" > "$root/offline.ads"
"$condor_py" "$c/condor.py" replay "$root/stage" > "$root/replay.jsonl"
"$py" "$c/condor.py" collect "$root/plan.json" "$root/assets" "$root/stage" "$root/imported" --offline-replay > "$root/collect.json"
"$py" "$c/verification/check_demo.py" "$root/plan.json" "$root/local" "$root/imported"
for copy in a b; do
    "$py" "$c/analysis.py" --plan "$root/plan.json" --assets "$root/assets" --results "$root/local" --expect-id "$campaign_id" --out "$root/derived-$copy" > "$root/derive-$copy.json"
done
diff -qr "$root/derived-a" "$root/derived-b"
cmp "$root/derive-a.json" "$root/derive-b.json"
"$py" "$c/native_smoke.py" prepare "$root/native"
"$py" "$c/native_smoke.py" replay "$root/native"
"$py" "$c/native_smoke.py" check "$root/native" --backend local
(cd "$root/native" && "$condor_py" -c 'import htcondor, pathlib; s=htcondor.Submit(pathlib.Path("native-smoke.sub").read_text()); ad,=s.jobs(); print(ad)') > "$root/native.ads"
"$py" scripts/retry_archive.py --csv "$root/historical.csv" > "$root/historical.txt"
cmp docs/retry/archive.csv "$root/historical.csv"
printf 'PASS offline framework verification, campaign %s\n' "$campaign_id"
