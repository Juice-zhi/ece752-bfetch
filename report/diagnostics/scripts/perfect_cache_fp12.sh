#!/usr/bin/env bash
# Diagnostic for fp_12: does a perfect data cache lose because stores leave the store queue earlier?
set -euo pipefail
cd /w/src && make -j8 cbp > /w/out/build.log 2>&1
T=/traces/fp/fp_12_trace.gz; A="--memory-disambiguation ideal_disjoint -b"
./cbp $A -N $T > /w/out/nopf.log 2>&1 &
./cbp $A -d -N $T > /w/out/perfd.log 2>&1 &
DIAG_HOLD_STORES=1 ./cbp $A -d -N $T > /w/out/perfd_hold.log 2>&1 &
wait
grep -H "^IPC\|miss in SQ" /w/out/nopf.log /w/out/perfd.log /w/out/perfd_hold.log
