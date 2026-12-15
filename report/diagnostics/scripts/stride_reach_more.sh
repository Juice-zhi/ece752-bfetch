#!/usr/bin/env bash
# Diagnostic: the stride prefetcher on all 105 traces with other reaches, and with slow memory.
#   d<n>         reach of n strides, unlimited memory bandwidth
#   d<n>_W<c>    the same with one L3 block from main memory every c cycles
# First the disabled check: without DIAG_STRIDE_DISTANCE the build must reproduce the stored stride logs.
set -uo pipefail
JOBS=${1:-20}; shift
sha256sum /w/strided/src/cbp
cd /traces
[ -n "${SKIP_CHECK:-}" ] || for t in int/int_22 infra/infra_2 web/web_21; do
  for w in "" "-W 10" "-W 20"; do
    ref=/ref/corrected/ideal_disjoint/stride; [ -n "$w" ] && ref=/ref/sens_corrected/W${w#-W }_stride
    r=$(find $ref -name "$(basename $t)_trace.log" | head -1)
    ( /w/strided/src/cbp --memory-disambiguation ideal_disjoint -b $w "./${t}_trace.gz" > /tmp/chk.$(basename $t)."${w// /}" 2>&1
      cmp -s /tmp/chk.$(basename $t)."${w// /}" "$r" && echo "same $t $w" || echo "DIFFERENT $t $w ($r)" ) &
  done
done; wait
one() {
  cfg=$1; t=$2; d=${cfg%%_*}; d=${d#d}; w=""; [[ $cfg == *_W* ]] && w="-W ${cfg##*_W}"
  o=/w/strided/out/all_$cfg/$(basename "${t%.gz}").log; mkdir -p "$(dirname "$o")"
  [ -s "$o" ] && grep -q '^IPC' "$o" && exit 0
  DIAG_STRIDE_DISTANCE=$d nice -n 19 /w/strided/src/cbp --memory-disambiguation ideal_disjoint -b $w "$t" > "$o.tmp" 2>&1 && mv "$o.tmp" "$o" || echo "FAILED $cfg $t"
}
export -f one
ALL=$(find . -name '*_trace.gz' -printf '%s %P\n' | sort -rn | cut -d' ' -f2)
for c in "$@"; do for t in $ALL; do echo "$c $t"; done; done | xargs -P "$JOBS" -L 1 bash -c 'one "$0" "$1"'
for c in "$@"; do echo "$c: $(ls /w/strided/out/all_$c/*.log | wc -l) logs"; done
