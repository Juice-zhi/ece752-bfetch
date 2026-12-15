#!/usr/bin/env bash
# Diagnostic: how much of each trace's gain is left when B-Fetch may prefetch only for the named loads.
set -uo pipefail
cd /w/only/src && make -j10 cbp > /w/only/out/build.log 2>&1 || { tail -20 /w/only/out/build.log; exit 1; }
A="--memory-disambiguation ideal_disjoint -b -N"
go() { name=$1; pcs=$2; mode=$3; trace=$4; K=$5
  DIAG_ONLY_PCS="$pcs" ./cbp $A -B $mode $K /traces/$trace > /w/only/out/$name.$mode.log 2>&1 || echo "FAILED $name $mode"; }
K="$KARGS"
for m in oracle core; do
  go infra_8.all "" $m infra/infra_8_trace.gz "$K" &
  go infra_8.main 4000006affe0 $m infra/infra_8_trace.gz "$K" &
  go infra_5.main 4000006affe0 $m infra/infra_5_trace.gz "$K" &
  go int_22.main 2a0d54 $m int/int_22_trace.gz "$K" &
  go int_22.list 2a0cd4,2a0cd8,2a0cdc,2a0ce0,2a0cf0 $m int/int_22_trace.gz "$K" &
done; wait
grep -H "^IPC" /w/only/out/*.oracle.log /w/only/out/*.core.log
