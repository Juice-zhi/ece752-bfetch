/*
  Copyright (C) ARM Limited 2008-2025  All rights reserved.                                                                                                                                                                                                                        

  All rights reserved.

  Redistribution and use in source and binary forms, with or without modification, are permitted provided that the following conditions are met:

  1. Redistributions of source code must retain the above copyright notice, this list of conditions and the following disclaimer.

  2. Redistributions in binary form must reproduce the above copyright notice, this list of conditions and the following disclaimer in the documentation and/or other materials provided with the distribution.

  3. Neither the name of the copyright holder nor the names of its contributors may be used to endorse or promote products derived from this software without specific prior written permission.

  THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS" AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
*/

// This file provides a sample predictor integration based on the interface provided.

#include "lib/sim_common_structs.h"
#include "my_cond_branch_predictor.h"
#include "lib/core_lookahead.h"
#include <cassert>
#include <optional>
#include <stdexcept>

// B-Fetch's lookahead reads RUNLTS through a private copy of its history.
// RUNLTS checkpoints its history per predicted branch and recomputes its lookup state
// from it when it trains, as main's train_checkpoint does for TAGE-SC-L. Its history
// update reads only the history it advances. So the resolved-prefix callback order
// needs no adapter change, and lookahead lookups in between change nothing it trains.
// A walk writes only its private history and the lookup scratch.
class RunltsLookahead : public CoreLookahead
{
    static constexpr size_t REGISTERS = 65;   // RUNLTS tracks registers 0 to 64
    bool active = false;
    std::optional<uint64_t> conditional_lookup;
    RegisterSet changed;                      // registers the walk may have changed since it started
    bool cleared = false;                     // make them unavailable instead of projecting them
public:
    // Projector reads for RBias, by outcome. Printed only when there are any.
    uint64_t reads_completed = 0, reads_projected = 0, reads_unavailable = 0;

    bool supports_isolated_observation() const override { return true; }
    bool uses_register_inputs() const override { return true; }
    void set_cleared_inputs(bool on) override { cleared = on; }
    void begin() override
    {
        if (active) throw std::logic_error("overlapping RUNLTS lookahead contexts");
        active = true;
        changed.reset();
        cbp2025_RUNLTS.lookahead_begin();
    }
    // With a register source, RBias sees the register values from the walk's start at its first
    // branch. From then on, each register that an instruction in flight at the start or a block
    // crossed since then writes takes the value projected for this branch. Without a projection it
    // becomes unavailable, as RUNLTS treats a register whose decoded writer has not executed. The
    // other registers keep their start values, including the ones RUNLTS aged out. Only registers
    // that RBias trusts at this branch are read, since the others cannot affect the prediction.
    // Cleared inputs project nothing, so every changed register becomes unavailable.
    void register_inputs(const ProjectedRegisterSource *source, uint64_t walk_id, uint64_t pc,
                         uint64_t depth, uint64_t cycle) override
    {
        if (!source || depth == 0) return;
        source->block_writes(walk_id, depth - 1, changed);
        if (depth == 1) {
            // At the start RUNLTS already holds the value of each register whose last decoded
            // writer has executed.
            RegisterSet inflight;
            source->inflight_writes(walk_id, inflight);
            for (size_t reg = 0; reg < REGISTERS; ++reg)
                if (inflight[reg] && cbp2025_RUNLTS.lookahead_reg(reg) == ~uint64_t{0}) changed.set(reg);
        }
        for (size_t reg = 0; reg < REGISTERS; ++reg) {
            if (!changed[reg] || !trusts_register(pc, reg)) continue;
            std::optional<ProjectedRegisterValue> value;
            if (!cleared) value = source->lookup({walk_id, pc, depth, cycle, reg});
            if (!value) {
                ++reads_unavailable;
                cbp2025_RUNLTS.lookahead_clear_reg(reg);
                continue;
            }
            ++(value->origin == ProjectedRegisterOrigin::projection ? reads_projected : reads_completed);
            cbp2025_RUNLTS.lookahead_set_reg(reg, value->value);
        }
    }
    bool predict(uint64_t pc) override
    {
        conditional_lookup = pc;
        return cbp2025_RUNLTS.lookahead_predict(pc);
    }
    void push(uint64_t pc, bool cond, bool indirect, bool taken, uint64_t target) override
    {
        // The walk does not know calls and returns, so it cannot advance the call stack history.
        const int br_type = cond ? 1 : (indirect ? 2 : 0);
        if (cond && conditional_lookup != pc)
            throw std::logic_error("RUNLTS conditional push does not own matching lookup");
        cbp2025_RUNLTS.lookahead_push(pc, br_type, taken, target);
        conditional_lookup.reset();
    }
    void end() override { active = false; conditional_lookup.reset(); }
    void set_observer_reg(uint64_t reg, uint64_t value) override { cbp2025_RUNLTS.lookahead_set_reg(reg, value); }
    bool trusts_register(uint64_t pc, uint64_t reg) const override { return cbp2025_RUNLTS.trusts_register(pc, reg); }
};

static uint64_t initial_seed;
const char *linked_predictor_family() { return "runlts"; }
uint64_t linked_predictor_seed() { return initial_seed; }

CoreLookahead *get_core_lookahead()
{
    static RunltsLookahead lookahead;
    return &lookahead;
}

//
// beginCondDirPredictor()
// 
// This function is called by the simulator before the start of simulation.
// It can be used for arbitrary initialization steps for the contestant's code.
//
void beginCondDirPredictor()
{
    get_core_lookahead()->end();
    cbp2025_RUNLTS.setup();
    initial_seed = cbp2025_RUNLTS.seed();
}

//
// notify_instr_fetch(uint64_t seq_no, uint8_t piece, uint64_t pc, const uint64_t fetch_cycle)
// 
// This function is called when any instructions(not just branches) gets fetched.
// Along with the unique identifying ids(seq_no, piece), PC of the instruction and fetch_cycle are also provided as inputs
//
void notify_instr_fetch(uint64_t seq_no, uint8_t piece, uint64_t pc, const uint64_t fetch_cycle)
{
}

//
// get_cond_dir_prediction(uint64_t seq_no, uint8_t piece, uint64_t pc, const uint64_t pred_cycle)
// 
// This function is called by the simulator for predicting conditional branches.
// input values are unique identifying ids(seq_no, piece) and PC of the branch.
// return value is the predicted direction. 
//
bool get_cond_dir_prediction(uint64_t seq_no, uint8_t piece, uint64_t pc, const uint64_t pred_cycle)
{
    return cbp2025_RUNLTS.predict(seq_no, piece, pc);
}

//
// spec_update(uint64_t seq_no, uint8_t piece, uint64_t pc, InstClass inst_class, const bool resolve_dir, const bool pred_dir, const uint64_t next_pc)
// 
// This function is called by the simulator for updating the history vectors and any state that needs to be updated speculatively.
// The function is called for all the branches (not just conditional branches). To faciliate accurate history updates, spec_update is called right
// after a prediction is made.
// input values are unique identifying ids(seq_no, piece), PC of the instruction, instruction class, predicted/resolve direction and the next_pc 
//
void spec_update(uint64_t seq_no, uint8_t piece, uint64_t pc, InstClass inst_class, const bool resolve_dir, const bool pred_dir, const uint64_t next_pc)
{
    assert(is_br(inst_class));
    int br_type = 0;
    switch (inst_class) {
    case InstClass::condBranchInstClass:
        br_type = 1; // cond(1)
        break;
    case InstClass::uncondDirectBranchInstClass:
        br_type = 0;
        break;
    case InstClass::uncondIndirectBranchInstClass:
        br_type = 2; // indirect(2)
        break;
    case InstClass::callDirectInstClass:
        br_type = 4; // call(4)
        break;
    case InstClass::callIndirectInstClass:
        br_type = 6; // call(4) + indirect(2)
        break;
    case InstClass::ReturnInstClass:
        br_type = 10; // ret(8) + indirect(2)
        break;
    default:
        assert(false);
    }

    if (inst_class == InstClass::condBranchInstClass) {
        cbp2025_RUNLTS.history_update(seq_no, piece, pc, br_type, pred_dir, resolve_dir, next_pc);
    } else {
        cbp2025_RUNLTS.TrackOtherInst(pc, br_type, pred_dir, resolve_dir, next_pc);
    }
}

//
// notify_instr_decode(uint64_t seq_no, uint8_t piece, uint64_t pc, const DecodeInfo& _decode_info, const uint64_t decode_cycle)
// 
// This function is called when any instructions(not just branches) gets decoded.
// Along with the unique identifying ids(seq_no, piece), PC of the instruction, decode info and cycle are also provided as inputs
//
// For the sample predictor implementation, we do not leverage decode information
void notify_instr_decode(uint64_t seq_no, uint8_t piece, uint64_t pc, const DecodeInfo& _decode_info, const uint64_t decode_cycle)
{
    const std::optional<uint64_t>& dst_reg = _decode_info.dst_reg_info;
    if (dst_reg.has_value() && 0 <= *dst_reg && *dst_reg <= 64) {
        cbp2025_RUNLTS.decode_notify(seq_no, piece, *dst_reg);
    }
}

//
// notify_agen_complete(uint64_t seq_no, uint8_t piece, uint64_t pc, const DecodeInfo& _decode_info, const uint64_t mem_va, const uint64_t mem_sz, const uint64_t agen_cycle)
// 
// This function is called when any load/store instructions complete agen.
// Along with the unique identifying ids(seq_no, piece), PC of the instruction, decode info, mem_va and mem_sz and agen_cycle are also provided as inputs
//
void notify_agen_complete(uint64_t seq_no, uint8_t piece, uint64_t pc, const DecodeInfo& _decode_info, const uint64_t mem_va, const uint64_t mem_sz, const uint64_t agen_cycle)
{
}

//
// notify_instr_execute_resolve(uint64_t seq_no, uint8_t piece, uint64_t pc, const bool pred_dir, const ExecuteInfo& _exec_info, const uint64_t execute_cycle)
// 
// This function is called when any instructions(not just branches) gets executed.
// Along with the unique identifying ids(seq_no, piece), PC of the instruction, execute info and cycle are also provided as inputs
//
// For conditional branches, we use this information to update the predictor.
// At the moment, we do not consider updating any other structure, but the contestants are allowed to  update any other predictor state.
void notify_instr_execute_resolve(uint64_t seq_no, uint8_t piece, uint64_t pc, const bool pred_dir, const ExecuteInfo& _exec_info, const uint64_t execute_cycle)
{
    const std::optional<uint64_t>& dst_reg = _exec_info.dec_info.dst_reg_info;
    if (dst_reg.has_value() && 0 <= *dst_reg && *dst_reg <= 64) {
        cbp2025_RUNLTS.execute_notify(seq_no, piece, *dst_reg, _exec_info.dst_reg_value.value());
    }

    const bool is_branch = is_br(_exec_info.dec_info.insn_class);
    if (is_branch) {
        if (is_cond_br(_exec_info.dec_info.insn_class)) {
            const bool _resolve_dir = _exec_info.taken.value();
            const uint64_t _next_pc = _exec_info.next_pc;
            cbp2025_RUNLTS.update(seq_no, piece, pc, _resolve_dir, pred_dir, _next_pc);
        } else {
            assert(pred_dir);
        }
    }
}

//
// notify_instr_commit(uint64_t seq_no, uint8_t piece, uint64_t pc, const bool pred_dir, const ExecuteInfo& _exec_info, const uint64_t commit_cycle)
// 
// This function is called when any instructions(not just branches) gets committed.
// Along with the unique identifying ids(seq_no, piece), PC of the instruction, execute info and cycle are also provided as inputs
//
// For the sample predictor implementation, we do not leverage commit information
void notify_instr_commit(uint64_t seq_no, uint8_t piece, uint64_t pc, const bool pred_dir, const ExecuteInfo& _exec_info, const uint64_t commit_cycle)
{
}

//
// endCondDirPredictor()
//
// This function is called by the simulator at the end of simulation.
// It can be used by the contestant to print out other contestant-specific measurements.
//
void endCondDirPredictor()
{
    get_core_lookahead()->end();
    cbp2025_RUNLTS.terminate();
    const auto &la = static_cast<const RunltsLookahead &>(*get_core_lookahead());
    if (la.reads_completed + la.reads_projected + la.reads_unavailable) {
        printf("RBias projected register reads, completed write :%lu\n", la.reads_completed);
        printf("RBias projected register reads, projection :%lu\n", la.reads_projected);
        printf("RBias projected register reads, unavailable :%lu\n", la.reads_unavailable);
    }
    std::fflush(stdout);
}
