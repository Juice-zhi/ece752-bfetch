#!/usr/bin/env bash
# Diagnostic: how many 64-byte blocks past the newest register value each B-Fetch prefetch reaches.
cd /w/only/src && make -j10 cbp > /w/only/out/build_dist.log 2>&1 || { tail -15 /w/only/out/build_dist.log; exit 1; }
A="--memory-disambiguation ideal_disjoint -b -N"; export DIAG_DISTANCE=1
go() { DIAG_ONLY_PCS="$2" ./cbp $A -B $3 $KARGS /traces/$4 > /w/only/out/dist.$1.$3.log 2>&1 || echo "FAILED $1 $3"; }
go infra_8 4000006affe0 oracle infra/infra_8_trace.gz & go infra_8 4000006affe0 core infra/infra_8_trace.gz &
go infra_5 4000006affe0 oracle infra/infra_5_trace.gz & go infra_5 4000006affe0 core infra/infra_5_trace.gz &
go int_22 2a0cd4,2a0cf0 oracle int/int_22_trace.gz & go int_22 2a0cd4,2a0cf0 core int/int_22_trace.gz & wait
grep -H "^IPC" /w/only/out/dist.*.log
