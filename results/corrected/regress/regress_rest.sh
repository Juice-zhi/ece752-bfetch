#!/usr/bin/env bash
# Remaining steps of remediation/simulator/regress.sh. ASan steps get a short timeout, capped
# output and up to three attempts, because GCC 12's ASan can loop on a deadly signal under the
# WSL2 kernel's 32-bit mmap randomization.
export PATH=/shim:$PATH
set -u
suite=remediation/simulator/tests
log=/proj/.worktrees/fix/results/regress_fix4.log
: > $log
step() {
    local tries=$1 limit=$2; shift 2
    local a
    for a in $(seq 1 "$tries"); do
        echo "=== $* (attempt $a, $(date +%H:%M:%S))" >> $log
        set -o pipefail
        if timeout "$limit" "$@" 2>&1 | head -c 5000000 >> $log; then
            echo "=== OK: $*" >> $log
            return 0
        else
            echo "=== FAILED (${PIPESTATUS[0]}): $* attempt $a" >> $log
        fi
    done
    return 1
}
step 3 300 python3 $suite/components.py
step 3 900 python3 $suite/check_bfetch_pipeline.py --mutations
step 1 900 bash $suite/check_resolved_history.sh
step 1 600 g++ -std=c++17 -O2 -fno-access-control -Icbp2025 -Icbp2025/lib $suite/bfetch_policy.cc -o /tmp/policy
step 1 600 /tmp/policy
step 1 1200 python3 remediation/simulator/verification/check_records.py
echo "=== done ($(date +%H:%M:%S))" >> $log
