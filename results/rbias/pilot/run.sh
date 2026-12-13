#!/usr/bin/env bash
# Variants of the RBias study. variants.patch adds them to the study's source, and the RBIAS_PILOT
# environment variable picks one. Without it the patched simulator prints the logs of the study's
# binary plus the core_view counters.
# The oracle drives and RUNLTS is scored on the same branches as in the study:
#   path        projected values for registers the path writes, start state for those in flight
#   seen        projected values only for registers the core mostly has at that branch, none for the
#               others
#   clear       no projection, so registers the walk may have changed become unavailable. This is
#               projected_rbias=2 in the current source
#   loaded      true values for path writes that a load in the same block decides, none for the others
#   seen-true   true values for path writes, but only where the core mostly has one at that branch
# RUNLTS drives:
#   core_view   the walk is unchanged. Counts which registers RBias has in the core when it predicts
#   drive-seen, drive-clear   RBias sees the values of the variant seen or clear
#   drive-true  RBias sees the true values along the true path, which no hardware has
# path, loaded, seen-true and core_view run on the 12 pilot traces, the others on all 105.
# Build, from the repository root. The cbp-dev image has no patch command, so patch on the host.
#   mkdir pilot_src && git archive 4b95b3f215dbe020a39052c24ea3ea0485035a66 cbp2025 | tar -x -C pilot_src --strip-components=1
#   patch -d pilot_src -p1 < results/rbias/pilot/variants.patch
#   docker run --rm -v "$PWD:/proj" -w /proj/pilot_src cbp-dev make -j8 cbp_runlts
# Run, with the traces in traces/. Existing logs are kept.
#   docker run --rm -v "$PWD:/proj" -e BIN=/proj/pilot_src/cbp_runlts cbp-dev bash /proj/results/rbias/pilot/run.sh [jobs]
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
export OUT=${OUT:-$HERE} BIN K="-K brtc=4096,mht=2048,width=4"
cd "${TRACES:-$HERE/../../../traces}"
run_one() {
    local variant=$1 trace=$2 args name=$1
    case $variant in
        path|seen|clear)      args="-B oracle $K,shadow=1,projected_rbias=1" ;;
        loaded|seen-true)     args="-B oracle $K,shadow=2" ;;
        core_view|drive-true) args="-B core $K" ;;
        drive-seen|drive-clear) args="-B core $K,projected_rbias=1"; name=${variant#drive-} ;;
        *) echo "unknown variant $variant"; return 1 ;;
    esac
    local log=$OUT/$variant/${trace%.gz}.log
    mkdir -p "$(dirname "$log")"
    if [ -s "$log" ] && grep -q '^IPC' "$log"; then return 0; fi
    if RBIAS_PILOT=$name "$BIN" --memory-disambiguation ideal_disjoint -b -N $args "$trace" > "$log.tmp" 2>&1; then mv "$log.tmp" "$log"; else echo "FAILED $variant $trace"; fi
}
export -f run_one
PILOT="web/web_21 fp/fp_1 int/int_21 fp/fp_8 infra/infra_5 infra/infra_8 infra/infra_1 int/int_15 web/web_14 compress/compress_0 int/int_22 infra/infra_7"
for v in ${VARIANTS:-seen-true loaded path seen core_view drive-true clear drive-seen drive-clear}; do
    case $v in
        seen|clear|drive-*) find . -name '*_trace.gz' -printf '%s %P\n' | sort -rn | sed "s/^[0-9]* /$v /" ;;
        *) for t in $PILOT; do echo "$v ${t}_trace.gz"; done ;;
    esac
done | xargs -P "${1:-12}" -L 1 bash -c 'run_one "$0" "$1"'
echo "variants done: $(find "$OUT" -name '*.log' | wc -l) logs, $(find "$OUT" -name '*.tmp' | wc -l) unfinished"
