#!/bin/bash
set -eu -o pipefail
# $1: clone of CVP, $2: roots from build.sh, $3: new scratch directory
root=$(git rev-parse --show-toplevel)
dest=$(realpath -m "$3")
builds=$(realpath "$2")
mkdir -p "$dest/cvp"
git -C "$1" archive eaa83ef341f1f0de1954bbd68761cd9877513b9b | tar -xC "$dest/cvp"
for v in cvp earliest upstream-607 import revised; do
  src="$builds/$v"
  if [ "$v" = cvp ]; then src="$dest/cvp"; fi
  g++ -std=c++17 -O1 -I"$src/lib" "$root/forensic/predictor/cache_reset.cc" "$src/lib/cache.cc" "$src/lib/parameters.cc" -o "$dest/$v-cache"
  sha256sum "$dest/$v-cache"
  "$dest/$v-cache"
done
for v in import revised; do
  src="$builds/$v"
  for test in shadow_seed arf; do
    if [ "$test" = arf ]; then suite=hardware; else suite=predictors; fi
    g++ -std=c++17 -O1 -I"$src/lib" -I"$src" "$root/audit/$suite/$test.cc" -o "$dest/$v-$test"
    sha256sum "$dest/$v-$test"
    "$dest/$v-$test"
  done
done
