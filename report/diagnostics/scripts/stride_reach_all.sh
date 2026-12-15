#!/usr/bin/env bash
# Diagnostic: the stride prefetcher with a reach of 16 strides on all 105 traces.
set -uo pipefail
cd /traces; export D=$1; mkdir -p /w/strided/out/all_d$D
one() { t=$1; o=/w/strided/out/all_d$D/$(basename "${t%.gz}").log; [ -s "$o" ] && exit 0
  DIAG_STRIDE_DISTANCE=$D /w/strided/src/cbp --memory-disambiguation ideal_disjoint -b "$t" > "$o.tmp" 2>&1 && mv "$o.tmp" "$o" || echo "FAILED $t"; }
export -f one
find . -name '*_trace.gz' -printf '%s %P\n' | sort -rn | cut -d' ' -f2 | xargs -P 28 -I{} bash -c 'one {}'
echo "logs: $(ls /w/strided/out/all_d$D/*.log | wc -l)"
