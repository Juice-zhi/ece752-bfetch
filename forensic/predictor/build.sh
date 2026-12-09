#!/bin/bash
# Extract a pinned tree into new scratch; use original targets/toolchain.
set -eu -o pipefail
up=$(realpath "$1")
dest=$(realpath -m "$2")
root=$(git rev-parse --show-toplevel)
here="$root/forensic/predictor"
mkdir "$dest"
for v in upstream-607 upstream-reset earliest import revised; do
  case "$v" in
    upstream-607|upstream-reset) repo="$up"; r=607496629452740887dc1b90a46834cc90dda1e0;;
    earliest) repo="$up"; r=7c98b2db91c5085d581a7ad5f6f640591c3491d8;;
    import) repo="$root"; r=9dd961f14ff42f6145f684d0d5489df379c98d49;;
    revised) repo="$root"; r=0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb;;
  esac
  src="$dest/$v"
  mkdir "$src"
  if [ "$repo" = "$up" ]; then
    git -C "$repo" archive "$r" | tar -xC "$src"
  else
    git -C "$repo" archive "$r" cbp2025 | tar -xC "$src" --strip-components=1
  fi
  if [ "$v" = earliest ]; then cp "$src"/sample_branch_predictor/my_cond_branch_predictor.* "$src"/; fi
  if [ "$v" = upstream-reset ]; then (cd "$src" && patch -p1 < "$here/patches/report-reset.diff"); fi
  make -C "$src" -j1 cbp > "$src/build.log" 2>&1
  sha256sum "$src/cbp"
done
