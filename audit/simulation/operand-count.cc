// Count decoded micro-ops where the guard on operand A could mask B or C.
#include <cstdint>
#include <cstdio>
#include <memory>
#include "trace_reader.h"

int main(int argc, char **argv) {
    for (int i = 1; i < argc; ++i) {
        TraceReader trace(argv[i]);
        uint64_t pieces = 0, affected = 0, memory = 0;
        while (auto inst = std::unique_ptr<db_t>(trace.get_inst())) {
            ++pieces;
            if (!inst->A.valid || inst->A.log_reg != Offset::ZeroOffset)
                continue;
            const bool reads_b = inst->B.valid && inst->B.log_reg != Offset::ZeroOffset;
            const bool reads_c = inst->C.valid && inst->C.log_reg != Offset::ZeroOffset;
            if (reads_b || reads_c) {
                ++affected;
                memory += inst->is_load || inst->is_store;
            }
        }
        std::printf("%s uops=%lu A_zero_with_nonzero_B_or_C=%lu memory_subset=%lu\n",
                    argv[i], pieces, affected, memory);
    }
}
