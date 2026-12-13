#!/usr/bin/env bash
# The sweeps of run_sens.sh on the corrected simulator: path confidence threshold, table sizes and
# main memory bandwidth. Binaries, core settings and memory disambiguation are those of
# run_corrected.sh, so its ideal_disjoint logs are the 0.75, 4096/2048 and unlimited points here.
#   C<t>_<pred>    -C <t> with t = 0.5, 0.6 or 0.9. The oracle's path confidence never falls below
#                  a threshold, so it is left out
#   T256_<pred>    the paper's tables, brtc=256 and mht=128
#   T1024_<pred>   a middle point, brtc=1024 and mht=512
#   W<n>_<cfg>     -W <n>, one L3 block from main memory every 10 or 20 cycles. No prefetching and
#                  stride are rerun at each value, because they have their own baseline there
# run_sens.sh ran 45 traces. This one runs all 105, like the corrected study.
# Existing logs are kept, so the script resumes after an interruption.
# Traces are read from ./traces, or from $TRACES if set. $CONFIGS limits the configurations.
#   docker run --rm -v "$PWD:/proj" cbp-dev bash /proj/scripts/run_sens_corrected.sh [jobs]
set -euo pipefail
JOBS=${1:-28}
export ROOT=$(cd "$(dirname "$0")/.." && pwd)
export OUT=${OUT:-$ROOT/results/sens_corrected}
cd "${TRACES:-$ROOT/traces}"
run_one() {
    local cfg=$1 trace=$2 setting=${1%_*} pred=${1##*_}
    local tables="brtc=4096,mht=2048" flags="" args bin=$ROOT/bin/cbp_corrected
    case $setting in
        C0.5|C0.6|C0.9) flags="-C ${setting#C}" ;;
        T256)           tables="brtc=256,mht=128" ;;
        T1024)          tables="brtc=1024,mht=512" ;;
        W10|W20)        flags="-W ${setting#W}" ;;
        *) echo "unknown setting $cfg"; return 1 ;;
    esac
    local k="-K $tables,width=4"
    case $pred in
        nopf)   args="-b -N" ;;
        stride) args="-b" ;;
        oracle) args="-b -N -B oracle $k" ;;
        tourn)  args="-b -N -B tournament $k" ;;
        tage)   args="-b -N -B core $k" ;;
        runlts) args="-b -N -B core $k"; bin=$ROOT/bin/cbp_runlts_corrected ;;
        *) echo "unknown predictor $cfg"; return 1 ;;
    esac
    local log=$OUT/$cfg/${trace%.gz}.log
    mkdir -p "$(dirname "$log")"
    if [ -s "$log" ] && grep -q '^IPC' "$log"; then return 0; fi
    if "$bin" --memory-disambiguation ideal_disjoint $args $flags "$trace" > "$log.tmp" 2>&1; then mv "$log.tmp" "$log"; else echo "FAILED $cfg $trace"; fi
}
export -f run_one
ALL=$(find . -name '*.gz' -printf '%s %P\n' | sort -rn | cut -d' ' -f2)
DEFAULT="C0.5_tourn C0.5_tage C0.5_runlts C0.9_tourn C0.9_tage C0.9_runlts
         T256_oracle T256_tourn T256_tage T256_runlts
         W10_nopf W10_oracle W10_tourn W10_tage W10_runlts W20_nopf W20_oracle W20_tourn W20_tage W20_runlts
         W10_stride W20_stride
         C0.6_tourn C0.6_tage C0.6_runlts T1024_oracle T1024_tourn T1024_tage T1024_runlts"
for c in ${CONFIGS:-$DEFAULT}; do
    for t in ${ONLY:-$ALL}; do echo "$c $t"; done
done | xargs -P "$JOBS" -L 1 bash -c 'run_one "$0" "$1"'
echo "sensitivity sweeps done: $(find "$OUT" -name '*.log' | wc -l) logs, $(find "$OUT" -name '*.tmp' | wc -l) failed"
