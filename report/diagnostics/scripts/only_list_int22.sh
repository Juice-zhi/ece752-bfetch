#!/usr/bin/env bash
# Diagnostic: which loads of the int_22 list loop matter.
cd /w/only/src; A="--memory-disambiguation ideal_disjoint -b -N"
go() { DIAG_ONLY_PCS="$2" ./cbp $A -B oracle $KARGS /traces/int/int_22_trace.gz > /w/only/out/$1.oracle.log 2>&1 || echo "FAILED $1"; }
go int_22.ptr 2a0cd4,2a0cf0 & go int_22.arc 2a0cd8,2a0cdc & go int_22.node 2a0ce0,2a0d00 & go int_22.arcnode 2a0cd8,2a0cdc,2a0ce0,2a0d00 & wait
for k in ptr arc node arcnode; do grep -H "^IPC\|^Prefetches issued" /w/only/out/int_22.$k.oracle.log; done
