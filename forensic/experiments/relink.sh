#!/usr/bin/env bash
# Mark one diagnostic string in a private archive of the revision, then execute
# the ordinary target before and after a forced link. Requires GNU make and g++.
set -eu -o pipefail
repo=$(realpath "${1:?repository}")
rev=$(git -C "$repo" rev-parse "${2:?SHA}^{commit}")
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT
if git -C "$repo" cat-file -e "$rev:cbp2025/Makefile" 2>/dev/null; then
    git -C "$repo" archive "$rev" cbp2025 | tar -x -C "$scratch"
    cd "$scratch/cbp2025"
else
    git -C "$repo" archive "$rev" | tar -x -C "$scratch"
    cd "$scratch"
fi
if test ! -e my_cond_branch_predictor.h && test -d sample_branch_predictor; then
    echo "Copying historical sample predictor to top-level contestant interface."
    cp sample_branch_predictor/my_cond_branch_predictor.{cc,h} .
fi
build() {
    if ! make -j2 cbp > "$scratch/build.txt" 2>&1; then
        cat "$scratch/build.txt" >&2
        exit 1
    fi
}
record() {
    echo "$1"
    sha256sum cbp lib/libcbp.a
    ./cbp -M
}
echo "$rev"
build
record clean
sed -i 's/Usage: missing # load\/store lanes/EXPERIMENT: missing # load\/store lanes/' lib/cbp.cc
build
record incremental
rm cbp
build
record relinked
