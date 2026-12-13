#!/usr/bin/env bash
# RUNLTS's RBias fed with projected register values, on the corrected simulator. Settings and
# traces are those of run_corrected.sh, whose ideal_disjoint results are the baselines.
#   runlts_rbias, runlts_addr, runlts_both   RUNLTS drives the lookahead, and the projector feeds
#                                            RBias, B-Fetch's addresses, or both
#   shadow_*   the oracle drives the lookahead, and a predictor is scored on the same branches:
#              TAGE-SC-L, then RUNLTS with the registers of the walk's start, with projected
#              values and with the true values along the path, which no hardware has
# The cleared setting and the other variants run with results/rbias/pilot/run.sh.
# Existing logs are kept, so the script resumes after an interruption.
#   docker run --rm -v "$PWD:/proj" cbp-dev bash /proj/scripts/run_rbias.sh [jobs]
set -euo pipefail
JOBS=${1:-28}
export ROOT=$(cd "$(dirname "$0")/.." && pwd)
export OUT=${OUT:-$ROOT/results/rbias}
export K="-K brtc=4096,mht=2048,width=4"
cd "${TRACES:-$ROOT/traces}"
run_one() {
    local cfg=$1 trace=$2 args bin=$ROOT/bin/cbp_runlts_rbias
    case $cfg in
        runlts_rbias)        args="-B core $K,projected_rbias=1" ;;
        runlts_addr)         args="-B core $K,projected_reg=1" ;;
        runlts_both)         args="-B core $K,projected_reg=1,projected_rbias=1" ;;
        shadow_tage)         args="-B oracle $K,shadow=1"; bin=$ROOT/bin/cbp_rbias ;;
        shadow_runlts)       args="-B oracle $K,shadow=1" ;;
        shadow_runlts_rbias) args="-B oracle $K,shadow=1,projected_rbias=1" ;;
        shadow_runlts_true)  args="-B oracle $K,shadow=2" ;;
        *) echo "unknown configuration $cfg"; return 1 ;;
    esac
    local log=$OUT/$cfg/${trace%.gz}.log
    mkdir -p "$(dirname "$log")"
    if [ -s "$log" ] && grep -q '^IPC' "$log"; then return 0; fi
    if "$bin" --memory-disambiguation ideal_disjoint -b -N $args "$trace" > "$log.tmp" 2>&1; then mv "$log.tmp" "$log"; else echo "FAILED $cfg $trace"; fi
}
export -f run_one
ALL=$(find . -name '*.gz' -printf '%s %P\n' | sort -rn | cut -d' ' -f2)
for c in ${CONFIGS:-shadow_runlts_rbias runlts_rbias shadow_runlts shadow_runlts_true shadow_tage runlts_addr runlts_both}; do
    for t in $ALL; do echo "$c $t"; done
done | xargs -P "$JOBS" -L 1 bash -c 'run_one "$0" "$1"'
echo "RBias study done: $(find "$OUT" -name '*.log' | wc -l) logs, $(find "$OUT" -name '*.tmp' | wc -l) failed"
