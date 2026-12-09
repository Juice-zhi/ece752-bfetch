#!/bin/bash
set -eu -o pipefail
# $1 pristine CBP Git repository; $2 CVP Git repository; $3 public secondary Git repository; $4 scratch
up=$(realpath "$1")
cvp=$(realpath "$2")
secondary=$(realpath "$3")
dest=$(realpath -m "$4")
mkdir -p "$dest"
root=$(git rev-parse --show-toplevel)
cd "$root"
p=forensic/predictor
bash "$p/build.sh" "$up" "$dest/build"
bash "$p/components.sh" "$cvp" "$dest/build" "$dest/components"
python3 "$p/frozen.py" "$dest/frozen"
python3 "$p/measure.py" reports "$dest/build" "$dest/observed" "$dest/reports"
python3 "$p/measure.py" project "$dest/build" "$dest/observed" "$dest/project"
python3 "$p/source_ids.py" "$up" "$cvp" > "$dest/sources.tsv"
cp -a "$dest/build/revised" "$dest/observed"
patch -d "$dest/observed" -p1 < "$p/patches/observe-predictor.diff"
make -C "$dest/observed" clean >/dev/null
make -C "$dest/observed" -j1 cbp > "$dest/observed/build.log" 2>&1
python3 "$p/measure.py" observation "$dest/build" "$dest/observed" "$dest/observation"
cp -a "$dest/observed" "$dest/train-sensitive"
patch -d "$dest/train-sensitive" -p1 < "$p/patches/delay-training.diff"
make -C "$dest/train-sensitive/lib" -j1 >/dev/null
rm "$dest/train-sensitive/cbp"
make -C "$dest/train-sensitive" cbp >/dev/null
python3 "$p/measure.py" deferred "$dest/build" "$dest/train-sensitive" "$dest/deferred"
cp -a "$dest/build/upstream-607" "$dest/checkpoint-control"
patch -d "$dest/checkpoint-control" -p1 < "$p/patches/always-consult.diff"
make -C "$dest/checkpoint-control/lib" -j1 >/dev/null
rm "$dest/checkpoint-control/cbp"
make -C "$dest/checkpoint-control" cbp >/dev/null
sha256sum "$dest/checkpoint-control/cbp"
"$dest/checkpoint-control/cbp" -b "$dest/reports/fp10k.gz" > "$dest/checkpoint-control.txt"
python3 "$p/public_copy.py" "$secondary" "$dest/secondary"
python3 "$p/public_events.py" "$dest/secondary" "$dest/events"
python3 "$p/public_histories.py" "$dest/secondary" "$dest/histories"
python3 "$p/frozen_offsets.py" "$dest/frozen/alloc.so" "$dest/frozen-offsets.json.gz"
