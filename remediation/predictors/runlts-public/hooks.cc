// Execute the external release's public CBP decoder / execution notification hooks.
#include "lib/sim_common_structs.h"
#include "my_cond_branch_predictor.cc"

void notify_instr_decode(uint64_t, uint8_t, uint64_t, const DecodeInfo&, uint64_t);
void notify_instr_execute_resolve(uint64_t, uint8_t, uint64_t, bool, const ExecuteInfo&, uint64_t);

int main() {
    cbp2025_RUNLTS.setup();
    DecodeInfo writer;
    writer.insn_class = InstClass::aluInstClass;
    writer.dst_reg_info = 3;
    notify_instr_decode(1, 0, 0x100, writer, 0);
    ExecuteInfo result;
    result.dec_info = writer;
    result.dst_reg_value = 0x1234;
    notify_instr_execute_resolve(1, 0, 0x100, false, result, 1);
    auto& reg = nRUNLTS::RegFileState.at(3);
    std::printf("\ncompleted valid=%d age=%llu\n", int(reg.valid), (unsigned long long)reg.ctr);
    assert(reg.valid && reg.ctr == 0);
    DecodeInfo reader;
    reader.insn_class = InstClass::storeInstClass;
    for (unsigned i = 0; i < 256; ++i)
        notify_instr_decode(2 + i, 0, 0x104, reader, 2 + i);
    std::printf("256 decodes without destination valid=%d age=%llu\n", int(reg.valid), (unsigned long long)reg.ctr);
    assert(reg.valid && reg.ctr == 0);
    writer.dst_reg_info = 4;
    for (unsigned i = 0; i < 256; ++i)
        notify_instr_decode(258 + i, 0, 0x108, writer, 258 + i);
    std::printf("256 more decodes with destination valid=%d age=%llu\n", int(reg.valid), (unsigned long long)reg.ctr);
    assert(!reg.valid && reg.ctr == 0);
}
