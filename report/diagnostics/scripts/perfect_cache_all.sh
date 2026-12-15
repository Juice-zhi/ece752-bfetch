#!/usr/bin/env bash
# Perfect data cache on all 105 traces with stores kept in the store queue for the L1 latency.
set -uo pipefail
mkdir -p /w/out/all; cd /traces
one() { t=$1; o=/w/out/all/$(basename "${t%.gz}").log; [ -s "$o" ] && grep -q '^IPC' "$o" && exit 0
  DIAG_HOLD_STORES=1 /w/src/cbp --memory-disambiguation ideal_disjoint -b -d -N "$t" > "$o.tmp" 2>&1 && mv "$o.tmp" "$o" || echo "FAILED $t"; }
export -f one
find . -name '*_trace.gz' -printf '%s %P\n' | sort -rn | cut -d' ' -f2 | xargs -P 20 -I{} bash -c 'one {}'
echo "logs: $(ls /w/out/all/*.log | wc -l)"
