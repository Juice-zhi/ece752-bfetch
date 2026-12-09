#!/usr/bin/env bash
# Run from the repository root. The destination must be new.
set -eu -o pipefail
scratch=$(realpath -m "${1:?supply new scratch directory}")
mkdir "$scratch"
bin="$PWD/bin/cbp_runlts_v5"
test "$(sha256sum "$bin" | cut -d' ' -f1)" = a2586fbf6da34759d408a03d2a2da22ea490987aa13e919f229447d5ed892378
prefix="$scratch/fp10k.gz"
python3 audit/predictors/trace_prefix.py cbp2025/sample_traces/fp/sample_fp_trace.gz 10000 "$prefix"
g++ -O2 -std=c++17 -shared -fPIC audit/predictors/allocation_fill.cc -o "$scratch/fill.so"
for spec in "zero 0 0" "byte17 17 1" "path 9952 8" "stack 12264 64" \
            "shadow0 0 0" "shadow1 0 0" "shadow2 0 0"; do
    read -r label offset length <<< "$spec"
    flags=()
    if [[ "$label" == shadow* ]]; then
        flags=(-B oracle -K "brtc=4096,mht=2048,width=4,probe=0,shadow=${label#shadow}")
    fi
    # Pass the treatment only to GDB's child. No breakpoint changes simulator data.
    LD_LIBRARY_PATH="${GDB_LIBRARY_PATH:-}" "${GDB:-gdb}" -nx -batch \
        -ex "set environment LD_PRELOAD $scratch/fill.so" \
        -ex 'set environment AUDIT_FILL 1' -ex "set environment AUDIT_OFFSET $offset" \
        -ex "set environment AUDIT_LENGTH $length" -x remediation/predictors/tests/frozen_state.gdb \
        --args "$bin" -b -N "${flags[@]}" "$prefix" > "$scratch/gdb-$label.log" 2>&1
    test "$(grep -c '^WATCH ' "$scratch/gdb-$label.log")" -eq 1
    grep -q '^PRED ' "$scratch/gdb-$label.log"
    grep -q 'exited normally' "$scratch/gdb-$label.log"
done
loader=()
if [[ -n "${AUDIT_LOADER:-}" ]]; then
    loader=("$AUDIT_LOADER" --library-path "${AUDIT_LIBRARY_PATH:?}")
fi
for mode in off core; do
    flags=()
    if [[ "$mode" == core ]]; then flags=(-B core -K brtc=4096,mht=2048,width=4,probe=0); fi
    "${VALGRIND:-valgrind}" --tool=memcheck --track-origins=yes --leak-check=no --num-callers=14 \
        --log-file="$scratch/mem-$mode.log" "${loader[@]}" "$bin" -b -N "${flags[@]}" "$prefix" \
        > "$scratch/mem-$mode.out" 2> "$scratch/mem-$mode.err"
    grep -q 'Uninitialised value was created by a heap allocation' "$scratch/mem-$mode.log"
    grep -q 'CBP2025_RUNLTS::setup()' "$scratch/mem-$mode.log"
    grep -q 'instructions = 10000' "$scratch/mem-$mode.out"
done
