#!/usr/bin/env bash
# Diagnostic: the stride prefetcher of the study with a longer reach, on the three large traces.
cd /w/strided/src && make -j16 cbp > /w/strided/out/build.log 2>&1 || { grep -n "error:" /w/strided/out/build.log | head; exit 1; }
for d in 2 8 16 32 64; do for t in infra/infra_8 infra/infra_5 int/int_22; do
  DIAG_STRIDE_DISTANCE=$d ./cbp --memory-disambiguation ideal_disjoint -b /traces/${t}_trace.gz > /w/strided/out/$(basename $t).d$d.log 2>&1 &
done; done; wait; grep -H "^IPC" /w/strided/out/*.d*.log
