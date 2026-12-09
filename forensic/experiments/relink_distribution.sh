#!/usr/bin/env bash
# Probe an archived 2018 binary distribution without redistributing its bytes.
set -eu -o pipefail
repo=$(realpath "${1:?valuePrediction checkout}")
rev=88ca12c6df04ce46935f4718384b6ba59135aa8a
dir=cvp1_sim_v5_noboost
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT
git -C "$repo" archive "$rev" "$dir"/{Makefile,cvp.h,libcvp.a,mypredictor.cc,mypredictor.h} | tar -x -C "$scratch"
cd "$scratch/$dir"
echo "$rev"
git -C "$repo" ls-tree "$rev:$dir" Makefile libcvp.a
build() {
    if ! make 'LIBS=-lcvp -no-pie' cvp > build.txt 2>&1; then cat build.txt; exit 1; fi
}
record() { echo "$1"; sha256sum cvp libcvp.a; ./cvp -w; }
build
record initial
python3 - <<'PY'
from pathlib import Path
p = Path('libcvp.a')
data = p.read_bytes()
before = b'Usage: missing window size:'
after  = b'CHECK: missing window size:'
assert len(before) == len(after) and data.count(before) == 1
p.write_bytes(data.replace(before, after))
PY
build
record incremental
rm cvp
build
record relinked
