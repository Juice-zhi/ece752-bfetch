#!/usr/bin/env bash
# Local shared-simulator regression suite. Run the matched sample matrix separately.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
make -C cbp2025 -j2 cbp
binary=cbp2025/cbp
suite=remediation/simulator/tests
sha256sum "$binary"
for test in core_timeline store_timeline ic_hierarchy touch_sources lane_throughput branch_direction shared check_cache_figure; do
    python3 "$suite/$test.py" "$binary"
done
python3 tests/check_retry.py
python3 tests/check_retry_cli.py
python3 "$suite/check_scheduler.py"
python3 "$suite/check_cache.py"
python3 "$suite/check_cache_cutoff.py"
python3 "$suite/components.py"
python3 "$suite/check_bfetch_pipeline.py" --mutations
bash "$suite/check_resolved_history.sh"
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
"${CXX:-g++}" -std=c++17 -O2 -fno-access-control -Icbp2025 -Icbp2025/lib \
    "$suite/bfetch_policy.cc" -o "$scratch/policy"
"$scratch/policy"
python3 remediation/simulator/verification/check_records.py
