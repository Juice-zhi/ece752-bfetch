#!/usr/bin/env bash
# The steps of remediation/simulator/regress.sh for the cbp-dev image, which has no git, plus the
# predictor and projector tests of remediation/integration. On the host, from the repository root:
#   pin=0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb
#   mkdir -p gitexport/$pin && git archive $pin | tar -x -C gitexport/$pin
#   docker run --rm -v "$PWD:/proj" -v "$PWD/gitexport:/gitexport" -e HEAD_REVISION="$(git rev-parse HEAD)" \
#       cbp-dev bash /proj/results/rbias/regress/run.sh
# Every test program links with -no-pie, because GCC 12's ASan can collide with a position
# independent executable under WSL2 and then never ends. Several steps build with ASan.
set -u
export ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
cd "$ROOT"
mkdir -p /tmp/shim /tmp/nopie
cp results/rbias/regress/git_shim.sh /tmp/shim/git
cp results/corrected/regress/gxx_no_pie.sh /tmp/nopie/g++
chmod +x /tmp/shim/git /tmp/nopie/g++
export PATH=/tmp/nopie:/tmp/shim:$PATH
suite=remediation/simulator/tests; new=remediation/integration/tests; binary=cbp2025/cbp; failed=0
step() {
    echo "=== $*"
    timeout 1800 "$@" 2>&1 | head -c 2000000
    if [ "${PIPESTATUS[0]}" = 0 ]; then echo "=== OK"; else echo "=== FAILED: $*"; failed=$((failed + 1)); fi
}
sha256sum "$binary"
for t in core_timeline store_timeline ic_hierarchy touch_sources lane_throughput branch_direction shared check_cache_figure; do
    step python3 $suite/$t.py "$binary"
done
step python3 tests/check_retry.py
step python3 tests/check_retry_cli.py
step python3 $suite/check_scheduler.py
step python3 $suite/check_cache.py
step python3 $suite/check_cache_cutoff.py
step python3 $suite/components.py
step python3 $suite/check_bfetch_pipeline.py --mutations
step bash $suite/check_resolved_history.sh
step g++ -std=c++17 -O2 -fno-access-control -Icbp2025 -Icbp2025/lib $suite/bfetch_policy.cc -o /tmp/policy
step /tmp/policy
step python3 remediation/simulator/verification/check_records.py
step python3 $new/predictor_mutants.py
asan="-std=c++17 -O1 -g1 -fno-access-control -fsanitize=address,undefined -fno-sanitize-recover=all -Icbp2025 -Icbp2025/lib"
step g++ -std=c++17 -Wall -Wextra -Werror -pedantic -Icbp2025/lib $new/projected_registers.cc -o /tmp/projected-registers
step /tmp/projected-registers
for t in projected_consumers projected_bfetch_loop; do
    step g++ $asan $new/$t.cc -o /tmp/$t
    step /tmp/$t
done
step g++ $asan $new/projected_rbias.cc cbp2025/predictors/runlts/my_cond_branch_predictor.cc -o /tmp/projected_rbias
ASAN_OPTIONS=detect_leaks=0 step /tmp/projected_rbias
echo "=== finished, $failed steps failed"
