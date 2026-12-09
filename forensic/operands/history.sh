#!/usr/bin/env bash
set -euo pipefail
: "${1:?upstream CBP checkout}" "${2:?CVP checkout}" "${3:?project checkout}"
inspect() {
    local repo=$1 rev=$2 prefix=$3
    git -C "$repo" show -s --format='%H parents %P' "$rev"
    for file in lib/uarchsim.cc lib/uarchsim.h lib/trace_reader.h; do
        local path="${prefix}$file"
        if git -C "$repo" cat-file -e "$rev:$path" 2>/dev/null; then
            echo "$path blob $(git -C "$repo" rev-parse "$rev:$path") sha256 $(git -C "$repo" show "$rev:$path" | sha256sum | cut -d' ' -f1)"
        fi
    done
    git -C "$repo" show "$rev:${prefix}lib/uarchsim.cc" | awk '
      /if \(inst->[ABC].valid\)/ {slot=$0}
      /if\(inst->A.log_reg != RFZERO\)/ {print NR, slot, $0}
    '
}
inspect "$2" 6620860424c0874b70d23f543b1fe6e13b0f1e54 ""
for rev in 7c98b2db91c5085d581a7ad5f6f640591c3491d8 607496629452740887dc1b90a46834cc90dda1e0; do inspect "$1" "$rev" ""; done
for rev in 9dd961f14ff42f6145f684d0d5489df379c98d49 1700180f864a2bc9a36183a3c2252bf6605d7f79 131fb6204a4ab1305c928ee29dc9df294fe3e66d 2e66acc75fe64261ed25cd164c0432658b31a84f 0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb; do inspect "$3" "$rev" cbp2025/; done
git -C "$1" log 6074966 --oneline -S 'if(inst->A.log_reg != RFZERO)' -- lib/uarchsim.cc
git -C "$3" log 0449ce4 --oneline -S 'if(inst->A.log_reg != RFZERO)' -- cbp2025/lib/uarchsim.cc
