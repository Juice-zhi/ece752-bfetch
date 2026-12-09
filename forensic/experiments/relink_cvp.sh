#!/usr/bin/env bash
# CVP1 requires explicit library builds. CVP2 recurses via an order-only edge.
set -eu -o pipefail
repo=$(realpath "${1:?CVP checkout}")
rev=$(git -C "$repo" rev-parse "${2:?commit}^{commit}")
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT
git -C "$repo" archive "$rev" | tar -x -C "$scratch"
cd "$scratch"
echo "$rev"
run_make() {
    if ! make "$@" > build.txt 2>&1; then cat build.txt; return 1; fi
}
build() {
    if grep -Fqx 'cvp: $(OBJ)' Makefile; then
        run_make -j2 -C lib
        # List dependent static library first on Debian with --as-needed.
        run_make -j2 'LIBS=-lcvp -lz' cvp
    else
        run_make -j2 cvp
    fi
}
record() {
    echo "$1"
    sha256sum cvp lib/libcvp.a
    ./cvp -M
}
build
record clean
sed -i 's/Usage: missing # load\/store lanes/EXPERIMENT: missing # load\/store lanes/' lib/cvp.cc
build
record incremental
rm cvp
build
record relinked
