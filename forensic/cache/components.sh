#!/bin/bash
set -euo pipefail
root=$(git rev-parse --show-toplevel)
suite="$root/forensic/cache"
up=$(realpath "$1")
dest=$(realpath -m "$2")
mkdir -p "$dest"
run_case() {
    local repository=$1 revision=$2 prefix=$3 name=$4
    shift 4
    local d="$dest/$name"
    mkdir "$d"
    git -C "$repository" archive "$revision" "${prefix}lib" | tar -x -C "$d"
    local src="$d/${prefix}lib"
    for path in cache.cc cache.h parameters.cc; do
        git -C "$repository" rev-parse "$revision:${prefix}lib/$path" | tr '\n' ' '
        sha256sum "$src/$path" | cut -d' ' -f1 | tr '\n' ' '
        echo "$revision ${prefix}lib/$path"
    done
    if [[ $name == invalid ]]; then
        patch -p1 -d "$d" < "$root/audit/cache/invalid-first.patch"
    fi
    g++ -O2 -std=c++17 "$@" -I"$src" "$suite/component.cc" "$src/cache.cc" "$src/parameters.cc" -o "$d/component"
    sha256sum "$d/component"
    "$d/component"
}
g++ --version | head -1
cvp=$(realpath "$3")
run_case "$cvp" d4cab874081139cf49a1862f59bd7610658bda55 '' cvp1 -DCVP1
run_case "$cvp" eaa83ef341f1f0de1954bbd68761cd9877513b9b '' cvp2
run_case "$up" 7c98b2db91c5085d581a7ad5f6f640591c3491d8 '' public
run_case "$up" 607496629452740887dc1b90a46834cc90dda1e0 '' upstream
for revision in 9dd961f14ff42f6145f684d0d5489df379c98d49 1700180f864a2bc9a36183a3c2252bf6605d7f79 131fb6204a4ab1305c928ee29dc9df294fe3e66d 0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb; do
    run_case "$root" "$revision" 'cbp2025/' "$revision" -DPROJECT
done
run_case "$root" 0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb 'cbp2025/' invalid -DPROJECT -DINVALID_FIRST
