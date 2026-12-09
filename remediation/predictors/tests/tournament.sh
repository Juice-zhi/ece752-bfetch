#!/usr/bin/env bash
# Run at the repository root. Keep each invocation's scratch and reports.
set -euo pipefail
: "${1:?usage: bash tournament.sh NEW-SCRATCH}"
scratch=$(realpath -m "$1")
mkdir "$scratch"
base=0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb
git archive "$base" cbp2025/lib | tar -x -C "$scratch"
testsrc=remediation/predictors/tests/tournament.cc
flags=(-std=c++17 -fno-access-control)
for build in original native sanitized; do
    case $build in
        original) opts=(-O2 -DORIGINAL -I"$scratch/cbp2025/lib");;
        native) opts=(-O2 -Icbp2025/lib);;
        sanitized) opts=(-O1 -g0 -no-pie -fsanitize=address,undefined -fno-sanitize-recover=all -Icbp2025/lib);;
    esac
    g++ "${flags[@]}" "${opts[@]}" "$testsrc" -o "$scratch/$build"
    for byte in 0 85 170 255; do
        MALLOC_PERTURB_=$byte "$scratch/$build" > "$scratch/$build-$byte.txt"
        cmp "$scratch/$build-0.txt" "$scratch/$build-$byte.txt"
    done
    echo "$build four fresh processes PASS"
done
# Reintroduce the old PC key test in both the lookup and insertion.
sed -e 's/local_spec\[i\].first == index/local_spec[i].first == pc/' \
    -e 's/= {index, TournamentPredictor::advance_local/= {pc, TournamentPredictor::advance_local/' \
    cbp2025/lib/bfetch.h > "$scratch/bfetch.h"
g++ "${flags[@]}" -O1 -I"$scratch" -Icbp2025/lib "$testsrc" -o "$scratch/alias-fault"
ulimit -c 0
set +e
"$scratch/alias-fault" > "$scratch/alias-fault.txt" 2>&1
rc=$?
set -e
test "$rc" -eq 134
grep -F 'actual[4] == (B + 4) * 64' "$scratch/alias-fault.txt"
echo "alias fault detected exit=$rc"
