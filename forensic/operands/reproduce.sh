#!/usr/bin/env bash
# Run from any directory. All source extraction, diagnostic edits and ELFs stay in scratch.
set -euo pipefail
suite=$(cd "$(dirname "$0")" && pwd)
project=$(git -C "$suite" rev-parse --show-toplevel)
scratch=${1:?Supply a new output directory}
mkdir "$scratch"
cd "$scratch"
scratch=$(pwd)
git clone -q https://github.com/ramisheikh/cbp2025 upstream
uprev=607496629452740887dc1b90a46834cc90dda1e0
oldrev=7c98b2db91c5085d581a7ad5f6f640591c3491d8
git -C upstream checkout -q --detach "$uprev"
mkdir results
for name in old upstream fix obs fixedobs; do
    if [[ "$name" == old ]]; then
        git -C upstream worktree add -q --detach "$scratch/old" "$oldrev"
        cp old/sample_branch_predictor/my_cond_branch_predictor.{cc,h} old/
    elif [[ "$name" != upstream ]]; then
        git -C upstream worktree add -q --detach "$scratch/$name" "$uprev"
        if [[ "$name" == fix || "$name" == fixedobs ]]; then
            patch -d "$name" -p1 < "$suite/own-operand.patch"
        fi
        if [[ "$name" == obs || "$name" == fixedobs ]]; then
            patch -d "$name" -p1 < "$suite/observe.patch"
        fi
    fi
    make -C "$name" -j2 cbp > "results/build-$name.txt" 2>&1
    python3 "$suite/chains.py" "$name/cbp" "runs/$name" > "results/$name.jsonl"
    if [[ "$name" != old ]]; then
        python3 "$suite/branch_tail.py" "$name/cbp" "branches/$name" > "results/branch.$name.txt"
    fi
    if [[ "$name" == fix || "$name" == upstream ]]; then
        python3 "$suite/chains.py" --default-config "$name/cbp" "runs/$name.default" > "results/$name.default.jsonl"
        g++ -O2 -std=c++17 -fno-access-control -DGZSTREAM_NAMESPACE=gz -I"$name" -I"$name/lib" \
          "$suite/load_helper.cc" "$name"/{cond_branch_predictor_interface,my_cond_branch_predictor}.o \
          "$name/lib/libcbp.a" -lz -o "helper-$name"
        "./helper-$name" > "results/helper-$name.txt"
        for trace in upstream/sample_traces/*/*.gz; do
            "$name/cbp" "$trace" > "results/$(basename "$trace" .gz).$name.txt"
        done
    fi
done
for rev in 9dd961f14ff42f6145f684d0d5489df379c98d49 1700180f864a2bc9a36183a3c2252bf6605d7f79 131fb6204a4ab1305c928ee29dc9df294fe3e66d 0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb; do
    short=${rev:0:7}
    mkdir "$short"
    git -C "$project" archive "$rev" cbp2025 | tar xf - -C "$short"
    make -C "$short/cbp2025" -j2 cbp >"results/build-$short.txt" 2>&1
    python3 "$suite/chains.py" "$short/cbp2025/cbp" "runs/$short" > "results/$short.jsonl"
done
g++ -O2 -std=c++17 -DGZSTREAM_NAMESPACE=gz -Iupstream/lib "$suite/scan.cc" upstream/lib/gzstream.cc -lz -o scan
for trace in upstream/sample_traces/*/*.gz; do
    sha256sum "$trace"
    ./scan "$trace"
done >results/scan.txt
python3 "$suite/decode_words.py" >results/encodings.txt
for name in obs fixedobs; do
    cp "runs/$name/madd_C.stderr" "results/madd_C.$name.txt"
    cp "branches/$name/after_31_taken_1.stderr" "results/branch31.$name.txt"
done
python3 "$suite/check.py" results
