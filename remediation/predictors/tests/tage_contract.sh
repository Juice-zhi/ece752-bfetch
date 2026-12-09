#!/usr/bin/env bash
# From any directory in the repository. The old build must exhibit each defect.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT
ref=0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb
source_file=remediation/predictors/tests/tage_contract.cc
git show "$ref":cbp2025/cbp2016_tage_sc_l.h >"$scratch/cbp2016_tage_sc_l.h"
cxx=${CXX:-g++}
"$cxx" --version | head -n 1
echo "old header $ref"
"$cxx" -std=c++17 -O1 -g -fsanitize=undefined -fno-sanitize-recover=all \
    -I"$scratch" "$source_file" -o "$scratch/before"
"$scratch/before" stock
if "$scratch/before" cursor >"$scratch/cursor.log" 2>&1; then
    echo "expected the old signed cursor to overflow" >&2
    exit 1
fi
grep "signed integer overflow" "$scratch/cursor.log"
echo "candidate header blob $(git hash-object cbp2025/cbp2016_tage_sc_l.h)"
"$cxx" -std=c++17 -O1 -g -fsanitize=undefined -fno-sanitize-recover=all \
    -DREPAIRED_TAGE -Icbp2025 "$source_file" -o "$scratch/after"
"$scratch/after" repaired
"$scratch/after" cursor
