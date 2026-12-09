#!/bin/bash
# Only emits source identities and exact diffs from existing revisions.
set -eu
root=$(git rev-parse --show-toplevel)
up=$(realpath "$1")
cvp=$(realpath "$2")
out=$(realpath "$3")
tmp=$(mktemp -d)
: > "$out/cache-history.diff"
for gitdir in "$root" "$up" "$cvp"; do
    git -C "$gitdir" remote get-url origin
done
for stage in 'd4cab874081139cf49a1862f59bd7610658bda55' 'eaa83ef341f1f0de1954bbd68761cd9877513b9b' '7c98b2db91c5085d581a7ad5f6f640591c3491d8' '607496629452740887dc1b90a46834cc90dda1e0' '9dd961f14ff42f6145f684d0d5489df379c98d49' '1700180f864a2bc9a36183a3c2252bf6605d7f79' '131fb6204a4ab1305c928ee29dc9df294fe3e66d' '2e66acc75fe64261ed25cd164c0432658b31a84f' '0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb'; do
    case "$stage" in
        d4cab*|eaa83*) repo="$cvp"; pre="";;
        7c98*|60749*) repo="$up"; pre="";;
        *) repo="$root"; pre="cbp2025/";;
    esac
    git -C "$repo" show -s --format='%H %P %s' "$stage"
    for f in cache.h cache.cc uarchsim.cc; do
        path="${pre}lib/$f"
        git -C "$repo" show "$stage:$path" > "$tmp/$stage-$f"
        echo "$path $(git -C "$repo" rev-parse "$stage:$path") $(sha256sum "$tmp/$stage-$f" | cut -d' ' -f1)"
    done
    if [[ -n "${previous:-}" ]]; then
        for f in cache.cc cache.h; do
            diff -u --label "$previous/lib/$f" --label "$stage/lib/$f" "$tmp/$previous-$f" "$tmp/$stage-$f" >> "$out/cache-history.diff" || test $? = 1
        done
    fi
    previous=$stage
done
