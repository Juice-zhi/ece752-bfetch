#!/usr/bin/env bash
# Usage: bash audit/hardware/prefix.sh ORIGINAL_ELF REINDEXED_ELF EMPTY_SCRATCH [FILTER_INIT]
set -eu
root=$(git rev-parse --show-toplevel)
mkdir "$3"
trace="$3/int100k.gz"
init=${4:-2}
echo "filter initial counter $init"
python3 "$root/audit/predictors/trace_prefix.py" "$root/cbp2025/sample_traces/int/sample_int_trace.gz" 100000 "$trace"
sha256sum "$trace" | cut -d' ' -f1
for arm in original reindexed; do
    bin=$1
    if [ "$arm" = reindexed ]; then bin=$2; fi
    for period in 0 64; do
        full="$3/$arm-$period.out"
        "$bin" -b -N -B oracle -M 1 -K "brtc=4096,mht=2048,width=4,filterinit=$init,probe=$period" "$trace" > "$full" 2>"$3/$arm-$period.err"
        echo "$arm period $period"
        rg '^instructions = 100000$' "$full" > /dev/null
        rg '^(cycles\s+=|Prefetches issued :|Retry (blocked candidates|eligible|issued|recovered PCs) :)' "$full"
    done
done
