set -uo pipefail
cd /w/why3 && g++ -std=c++17 -O2 -DNDEBUG -DGZSTREAM_NAMESPACE=gz -I/w/fp12/src -I/w/fp12/src/lib stall2.cc /w/fp12/src/lib/gzstream.cc -lz -o stall2 2> build3.log || { tail -20 build3.log; exit 1; }
for t in infra/infra_8 infra/infra_5 int/int_22 infra/infra_15 int/int_32 int/int_18 int/int_23 infra/infra_10 infra/infra_14 infra/infra_4 infra/infra_7; do
  ./stall2 /traces/${t}_trace.gz > s2_$(basename $t).txt 2>&1 &
done; wait
for t in infra_8 infra_5 int_22 infra_15 int_32 int_18 int_23 infra_10 infra_14 infra_4 infra_7; do grep "^SUMMARY\|^REGULAR\|^  load" s2_$t.txt | head -6; done
