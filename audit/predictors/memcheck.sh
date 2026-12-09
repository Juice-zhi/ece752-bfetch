#!/usr/bin/env bash
# Run from the repo root, supplying a clean native cbp and an empty scratch directory.
# VALGRIND may name an absolute Memcheck executable. Set AUDIT_LOADER and
# AUDIT_LIBRARY_PATH only when a private matching glibc runtime is being used.
set -euo pipefail
native=$(realpath "$1")
scratch=$(realpath -m "$2")
mkdir "$scratch"
prefix="$scratch/fp10k.gz"
python3 audit/predictors/trace_prefix.py cbp2025/sample_traces/fp/sample_fp_trace.gz 10000 "$prefix"
loader=()
if [[ -n "${AUDIT_LOADER:-}" ]]; then
  loader=("$AUDIT_LOADER" --library-path "${AUDIT_LIBRARY_PATH:?}")
fi
for family in frozen native; do
  binary="$PWD/bin/cbp_runlts_v5"
  period=0
  if [[ "$family" == native ]]; then binary="$native"; period=64; fi
  for mode in off core; do
    flags=()
    if [[ "$mode" == core ]]; then
      flags=(-B core -K "brtc=4096,mht=2048,width=4,probe=$period")
    fi
    base="$scratch/$family-$mode"
    "${VALGRIND:-valgrind}" --tool=memcheck --track-origins=yes --leak-check=no \
      --num-callers=12 --log-file="$base.log" "${loader[@]}" "$binary" -b -N \
      "${flags[@]}" "$prefix" > "$base.stdout" 2> "$base.stderr"
    rg 'ERROR SUMMARY' "$base.log"
    rg 'instructions = 10000' "$base.stdout"
  done
done
