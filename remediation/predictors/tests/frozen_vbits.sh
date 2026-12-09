#!/usr/bin/env bash
# Inspect Memcheck's definedness bitmap at object publication. Requires frozen_debug.sh output.
# Performs separate off/core runs using actual bytes from Memcheck's allocator.
set -eu -o pipefail
prior=$(realpath "${1:?supply frozen_debug.sh output directory}")
out=$(realpath -m "${2:?supply a new directory}")
mkdir "$out"
bin="$PWD/bin/cbp_runlts_v5"
test "$(sha256sum "$bin" | cut -d' ' -f1)" = a2586fbf6da34759d408a03d2a2da22ea490987aa13e919f229447d5ed892378
loader=()
if [[ -n "${AUDIT_LOADER:-}" ]]; then loader=("$AUDIT_LOADER" --library-path "${AUDIT_LIBRARY_PATH:?}"); fi
for label in off core off-reference core-reference; do
    mode=${label%-reference}
    tagged=1
    if [[ "$label" == *-reference ]]; then tagged=0; fi
    # The Memcheck stack gives the address of the last byte of CALL new in this ELF.
    # Compute the mapping for the same invocation on this runtime and verify at stop.
    ret=$(awk '/by 0x[0-9a-fA-F]+: CBP2025_RUNLTS::setup\(\)/ {sub(":", "", $3); print $3; exit}' \
        "$prior/mem-$mode.log")
    test -n "$ret"
    publish=$((ret - 0x51d54 + 0x5259e))
    flags=()
    if [[ "$mode" == core ]]; then flags=(-B core -K brtc=4096,mht=2048,width=4,probe=0); fi
    base="$out/$label"
    "${VALGRIND:-valgrind}" --tool=memcheck --vgdb=full --vgdb-error=0 --vgdb-prefix="$base-pipe" \
        --track-origins=yes --leak-check=no --num-callers=14 --log-file="$base.log" \
        "${loader[@]}" "$bin" -b -N "${flags[@]}" "$prior/fp10k.gz" > "$base.out" 2> "$base.err" &
    pid=$!
    trap 'kill "$pid" 2>/dev/null || true' EXIT
    for i in {1..100}; do
        if compgen -G "$base-pipe-from-vgdb*" >/dev/null; then break; fi
        if ! kill -0 "$pid" 2>/dev/null; then break; fi
        sleep .1
    done
    # GDB can use its own shared libraries. The simulated process is already running.
    LD_LIBRARY_PATH="${GDB_LIBRARY_PATH:-}" "${GDB:-gdb}" -nx -batch \
        -ex "target remote | ${VGDB:-vgdb} --vgdb-prefix=$base-pipe --pid=$pid" \
        -ex "set \$tagged=$tagged" -ex "set \$publish=$publish" -x remediation/predictors/tests/frozen_vbits.gdb \
        > "$base-gdb.log" 2>&1
    wait "$pid"
    trap - EXIT
    grep -q 'CBP2025_RUNLTS::setup()' "$base-gdb.log"
    grep -q 'instructions = 10000' "$base.out"
done
