#!/usr/bin/env bash
set -euo pipefail
out=$(realpath -m "$2")
src=$(realpath "$1")
here=$(cd "$(dirname "$0")" && pwd)
mkdir "$out"
git -C "$src" archive 607496629452740887dc1b90a46834cc90dda1e0 | tar xf - -C "$out"
cd "$out"
make clean > build.log 2>&1
make -j2 cbp >> build.log 2>&1
g++ -O2 -std=c++17 -c "$here/grants.cc" -o grants.o
g++ -o observed grants.o cond_branch_predictor_interface.o my_cond_branch_predictor.o \
  -Wl,--wrap=_ZN17resource_scheduleC1Em,--wrap=_ZN17resource_schedule8scheduleEmm,--wrap=_ZN17resource_schedule12try_scheduleEm -Llib -lcbp -lz
sha256sum cbp observed sample_traces/{int,fp}/*.gz > ids.txt
for tr in int fp; do
    input=sample_traces/$tr/sample_${tr}_trace.gz
    ./cbp "$input" > "$tr.stock" 2> "$tr.stock-err"
    ./observed "$input" > "$tr.observed" 2> "$tr.ledger"
    cmp "$tr.stock" "$tr.observed"
    ABSOLUTE_REFERENCE=1 ./observed "$input" > "$tr.reference" 2> "$tr.reference-ledger"
done
