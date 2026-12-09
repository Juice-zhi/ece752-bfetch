#!/usr/bin/env bash
# Input is a local clone of rileytuttle/valuePrediction.
set -euo pipefail
suite=$(cd "$(dirname "$0")" && pwd)
mirror=$1
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
rev=88ca12c6df04ce46935f4718384b6ba59135aa8a
blob="$rev:cvp1_sim_v5_noboost/libcvp.a"
git -C "$mirror" show "$blob" > "$tmp/libcvp.a"
git -C "$mirror" rev-parse "$blob"
(cd "$tmp" && sha256sum libcvp.a && ar t libcvp.a)
nm -C "$tmp/libcvp.a" > "$tmp/symbols"
awk '/resource_schedule|NUM_LDST_LANES|NUM_ALU_LANES/{print; count++} END{print "matching symbols", count+0}' "$tmp/symbols"
# Only the declarations used by the original one-argument ABI witness.
cat > "$tmp/resource_schedule.h" <<'DECL'
class resource_schedule {
    uint64_t *sched;
    uint64_t depth, width, base_cycle;
public:
    explicit resource_schedule(uint64_t);
    ~resource_schedule();
    uint64_t schedule(uint64_t);
    void advance_base_cycle(uint64_t);
};
DECL
g++ -std=c++17 -I"$tmp" -c "$suite/legacy_witness.cc" -o "$tmp/witness.o"
if g++ "$tmp/witness.o" "$tmp/libcvp.a" -o "$tmp/witness" 2>"$tmp/link.log"; then
    "$tmp/witness"
else
    rg -o 'undefined reference to .resource_schedule[^’\x27]*' "$tmp/link.log" | sort -u
    echo 'Component witness could not link against CVPv5'
fi
