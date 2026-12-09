#!/usr/bin/env bash
# Controlled C++ allocation-state perturbation for the frozen project ELF.
set -euo pipefail
scratch=$(realpath -m "$1")
mkdir "$scratch"
g++ -std=c++17 -fPIC -shared -O2 audit/predictors/allocation_fill.cc -o "$scratch/allocation_fill.so"
for mode in core off; do
  flags=()
  if [[ "$mode" == core ]]; then flags=(-B core -K brtc=4096,mht=2048,width=4,probe=0); fi
  for byte in 0 1; do
    for trial in 1 2; do
      base="$scratch/$mode-$byte-$trial"
      LD_PRELOAD="$scratch/allocation_fill.so" AUDIT_FILL="$byte" bin/cbp_runlts_v5 -b -N \
        "${flags[@]}" cbp2025/sample_traces/fp/sample_fp_trace.gz > "$base.out" 2> "$base.err"
      rg 'audit_filled_allocations=1$' "$base.err"
      rg '^CondDirect|^Prefetches issued|^instructions =|^cycles\s*=' "$base.out"
    done
  done
done
