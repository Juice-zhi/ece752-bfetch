#pragma once

#include <initializer_list>
#include <cassert>
#include <cstdint>

// Trace source identities: r0..r64 are tracked, r65 is architectural zero.
// Invalid operands have no register identity and must never index the scoreboard.
template <class Instruction, class Visitor>
void for_each_source(const Instruction &inst, Visitor visit)
{
    constexpr uint64_t zero_register = 65;
    for (const auto *operand : {&inst.A, &inst.B, &inst.C}) {
        if (!operand->valid) continue;
        assert(operand->log_reg <= zero_register);
        if (operand->log_reg != zero_register) visit(operand->log_reg);
    }
}
