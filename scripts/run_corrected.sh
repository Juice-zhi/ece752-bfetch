#!/usr/bin/env bash
# The study on the corrected simulator: main at ec54ca3 plus the trace reader fix and the restored,
# ported and initialized RUNLTS of this branch, built as bin/cbp_corrected and bin/cbp_runlts_corrected.
# The core always predicts branches perfectly (-b). Only the lookahead predictor varies, with
# the v5 B-Fetch settings. Stride prefetching is off unless noted. ideal_disjoint matches the
# CBP2025 contract of oracle memory disambiguation. conservative is the simulator's default.
# Existing logs are kept, so the script resumes after an interruption.
# Traces are read from ./traces, or from $TRACES if set.
#   docker run --rm -v 'E:\ECE752-BFetch:/proj' cbp-dev bash /proj/scripts/run_corrected.sh [jobs]
set -euo pipefail
JOBS=${1:-28}
export ROOT=$(cd "$(dirname "$0")/.." && pwd)
export OUT=$ROOT/results/corrected
export K="-K brtc=4096,mht=2048,width=4"
cd "${TRACES:-$ROOT/traces}"
run_one() {
    local pol=$1 cfg=$2 trace=$3 args bin=$ROOT/bin/cbp_corrected
    case $cfg in
        nopf)        args="-b -N" ;;
        stride)      args="-b" ;;
        perfd)       args="-b -d -N" ;;
        bf_oracle)   args="-b -N -B oracle $K" ;;
        bf_tourn)    args="-b -N -B tournament $K" ;;
        bf_tage)     args="-b -N -B core $K" ;;
        bf_runlts)   args="-b -N -B core $K"; bin=$ROOT/bin/cbp_runlts_corrected ;;
        oracle_p64)  args="-b -N -B oracle $K,probe=64" ;;
        tage_p64)    args="-b -N -B core $K,probe=64" ;;
        oracle_proj) args="-b -N -B oracle $K,projected_reg=1" ;;
        tage_proj)   args="-b -N -B core $K,projected_reg=1" ;;
        *) echo "unknown configuration $cfg"; return 1 ;;
    esac
    local log=$OUT/$pol/$cfg/${trace%.gz}.log
    mkdir -p "$(dirname "$log")"
    if [ -s "$log" ] && grep -q '^IPC' "$log"; then return 0; fi
    if "$bin" --memory-disambiguation "$pol" $args "$trace" > "$log.tmp" 2>&1; then mv "$log.tmp" "$log"; else echo "FAILED $pol $cfg $trace"; fi
}
export -f run_one
ALL=$(find . -name '*.gz' -printf '%s %P\n' | sort -rn | cut -d' ' -f2)
{
    for c in nopf bf_oracle bf_tage bf_runlts bf_tourn; do for t in $ALL; do echo "ideal_disjoint $c $t"; done; done
    for c in nopf bf_oracle bf_tage bf_runlts; do for t in $ALL; do echo "conservative $c $t"; done; done
    for c in tage_p64 oracle_p64 tage_proj oracle_proj stride perfd; do for t in $ALL; do echo "ideal_disjoint $c $t"; done; done
} | xargs -P "$JOBS" -L 1 bash -c 'run_one "$0" "$1" "$2"'
echo "corrected study done: $(find "$OUT" -name '*.log' | wc -l) logs, $(find "$OUT" -name '*.tmp' | wc -l) failed"
