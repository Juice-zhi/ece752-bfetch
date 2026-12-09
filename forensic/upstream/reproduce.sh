#!/usr/bin/env bash
# Clean source export and build, two bundled traces, and a reporting-window control.
set -euo pipefail
dir=$(mktemp -d)
printf 'Evidence directory %s\n' "$dir"
git clone --quiet https://github.com/ramisheikh/cbp2025 "$dir/git"
main=607496629452740887dc1b90a46834cc90dda1e0
printed=c4953f57b53fab15c0068a286f4f4e4a4f579cdf
for rev in "$main" "$printed"; do
  mkdir "$dir/$rev"
  git -C "$dir/git" archive "$rev" | tar -xC "$dir/$rev"
  (
    cd "$dir/$rev"
    if [[ $rev == "$printed" ]]; then
      ln -s sample_branch_predictor/my_cond_branch_predictor.cc .
      ln -s sample_branch_predictor/my_cond_branch_predictor.h .
    fi
    make clean > clean.log 2>&1
    make -j2 > build.log 2>&1
    sha256sum cbp sample_traces/*/*.gz
    for category in int fp; do
      trace="sample_traces/$category/sample_${category}_trace.gz"
      ./cbp "$trace" > "$category.log" 2>&1
      if [[ $rev == "$main" ]]; then
        n=$(awk '/^instructions =/ {print $3}' "$category.log")
        ./cbp -E "$((n/2))" "$trace" > "$category-half.log" 2>&1
      fi
    done
    if [[ $rev == "$main" ]]; then
      for byte in 85 170; do
        MALLOC_PERTURB_="$byte" ./cbp sample_traces/int/sample_int_trace.gz > "int-fill$byte.log" 2>&1
      done
    fi
  )
done
