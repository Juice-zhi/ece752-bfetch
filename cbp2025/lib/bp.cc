/*

Copyright (c) 2019, North Carolina State University
All rights reserved.

Redistribution and use in source and binary forms, with or without modification, are permitted provided that the following conditions are met:

1. Redistributions of source code must retain the above copyright notice, this list of conditions and the following disclaimer.

2. Redistributions in binary form must reproduce the above copyright notice, this list of conditions and the following disclaimer in the documentation and/or other materials provided with the distribution.

3. The names “North Carolina State University”, “NCSU” and any trade-name, personal name,
trademark, trade device, service mark, symbol, image, icon, or any abbreviation, contraction or
simulation thereof owned by North Carolina State University must not be used to endorse or promote products derived from this software without prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS" AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL,
SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF
THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.

*/

// Author: Eric Rotenberg (ericro@ncsu.edu)
// Modified by A. Seznec (andre.seznec@inria.fr) to include TAGE-SC-L predictor and the ITTAGE indirect branch predictor

#include <stdio.h>
#include <inttypes.h>
#include <assert.h>
#include <iostream>
#include <numeric>
#include <cstdlib>
#include "sim_common_structs.h"
#include "bp.h"
#include "cbp.h"
#include "parameters.h"

#include "parameters.h"

bp_t::bp_t()
{
   if(!PERFECT_INDIRECT_PRED)
   {
       ITTAGE = new IPREDICTOR();
   }

   // Initialize measurements.
   //meas_conddir_n = 0;
   //meas_conddir_m = 0;
   //meas_jumpdir_n = 0;
   //meas_jumpind_n = 0;
   //meas_jumpind_m = 0;
   //meas_jumpret_n = 0;
   //meas_jumpret_m = 0;
   //meas_notctrl_n = 0;
   //meas_notctrl_m = 0;

   meas_conddir_n_per_epoch.clear();
   meas_conddir_m_per_epoch.clear();
   meas_jumpdir_n_per_epoch.clear();
   meas_jumpind_n_per_epoch.clear();
   meas_jumpind_m_per_epoch.clear();
   meas_jumpret_n_per_epoch.clear();
   meas_jumpret_m_per_epoch.clear();
   meas_notctrl_n_per_epoch.clear();
   meas_notctrl_m_per_epoch.clear();
   meas_cycles_on_wrong_path_per_epoch.clear();
}

bp_t::~bp_t() { delete ITTAGE; }

// Returns true if instruction is a mispredicted branch.
// Also updates all branch predictor structures as applicable.
bool bp_t::predict(uint64_t seq_no, uint8_t piece, InstClass inst_class, uint64_t pc, bool taken,
                   uint64_t next_pc, uint64_t pred_cycle)
{
   bool pred_taken = false;
   uint64_t pred_target;
   bool misp;

   if (inst_class == InstClass::condBranchInstClass)
   {
      // CONDITIONAL BRANCH

      // The trace carries direction separately: a taken target can equal pc + 4.

      // Make prediction.
      //pred_taken= TAGESCL->GetPrediction (pc);
      pred_taken = get_cond_dir_prediction (seq_no, piece, pc, pred_cycle);
      
      // Determine if mispredicted or not.
      misp = (pred_taken != taken);
      
      if(MISP_REDUCTION_PERC != 0 && misp)
      {
          const bool flip_mispred = (MISP_REDUCTION_PERC == 100) ? true : (static_cast<uint64_t>(rand_r(&mispred_correction_seed)%100) < MISP_REDUCTION_PERC);
          if(flip_mispred)
          {
              misp = false;
              pred_taken =  taken;
          }
      }
      
      /* A. Seznec: uodate TAGE-SC-L*/
      //TAGESCL-> UpdatePredictor (pc , 1,  taken, pred_taken, next_pc);
      //UpdateCondDirPredictor (pc , 1,  taken, pred_taken, next_pc);
 
      //// InOrder Update Option
      //spec_update(seq_no, piece, pc, inst_class, taken, pred_taken, next_pc);
      //temp_predictor_update_hook(seq_no, piece, pc, taken,pred_taken, next_pc);
      // OOO Update Option

      // Update measurements.
      meas_conddir_n_per_epoch.back()++;
      meas_conddir_m_per_epoch.back() += misp;
   }
   else if (inst_class == InstClass::uncondDirectBranchInstClass || inst_class == InstClass::callDirectInstClass) {
      // CALL OR JUMP DIRECT

      // Target of JAL or J (rd=x0) will be available in either the fetch stage (BTB hit)
      // or the pre-decode/decode stage (BTB miss), so these are not predicted.
      // Never mispredicted.
      misp = false;
      
      /* A. Seznec: update branch  histories for TAGE-SC-L and ITTAGE */
      //TAGESCL->TrackOtherInst(pc , 0,  true,next_pc);
      //TrackOtherInst(pc , 0,  true,next_pc);
      // Update measurements.
      meas_jumpdir_n_per_epoch.back()++;
   }
   else if (inst_class == InstClass::uncondIndirectBranchInstClass || inst_class == InstClass::callIndirectInstClass || inst_class==InstClass::ReturnInstClass) 
   {
      const bool is_ret = (inst_class == InstClass::ReturnInstClass);
      const bool ind_not_ret = !is_ret;
      meas_jumpind_n_per_epoch.back() += ind_not_ret;
      meas_jumpret_n_per_epoch.back() += is_ret;
      if (PERFECT_INDIRECT_PRED)
      {
          misp = false;
         // Update measurements.
      }
      else
      {
         // Make prediction.
         pred_target= ITTAGE->GetPrediction (pc);

         // Determine if mispredicted or not.
         misp = (pred_target != next_pc);
      
         /* A. Seznec: update ITTAGE*/

      
         // Update measurements.
         meas_jumpind_m_per_epoch.back() += !is_ret && misp;
         meas_jumpret_m_per_epoch.back() += is_ret && misp;
      }


      /* A. Seznec: update history for TAGE-SC-L */
      //TAGESCL->TrackOtherInst(pc , 2,  true,next_pc);
      //TrackOtherInst(pc , 2,  true,next_pc);
   }
   else
   {
      // not a control-transfer instruction
      misp = (next_pc != pc + 4);

      // Update measurements.
      meas_notctrl_n_per_epoch.back()++;
      meas_notctrl_m_per_epoch.back()+=misp;
   }

   return(misp);
}

// Publish actual history only once the resolved program-order prefix permits it.
void bp_t::resolve_history(uint64_t seq, uint8_t piece, uint64_t pc, InstClass cls,
                           bool taken, bool predicted, uint64_t next_pc)
{
   spec_update(seq, piece, pc, cls, taken, predicted, next_pc);
   if (!PERFECT_INDIRECT_PRED) {
      if (cls == InstClass::uncondDirectBranchInstClass || cls == InstClass::callDirectInstClass)
         ITTAGE->TrackOtherInst(pc, next_pc);
      else if (is_uncond_ind_br(cls)) {
         // UpdatePredictor consumes fields populated by the immediately
         // preceding lookup. Intervening dynamic branches change those fields.
         ITTAGE->GetPrediction(pc);
         ITTAGE->UpdatePredictor(pc, next_pc);
      }
   }
}

void bp_t::notify_begin_new_epoch()
{
    meas_conddir_n_per_epoch.emplace_back(0);   // # conditional branches
    meas_conddir_m_per_epoch.emplace_back(0);   // # mispredicted conditional branches

    meas_jumpdir_n_per_epoch.emplace_back(0);   // # jumps, direct

    meas_jumpind_n_per_epoch.emplace_back(0);   // # jumps, indirect
    meas_jumpind_m_per_epoch.emplace_back(0);   // # mispredicted jumps, indirect

    meas_jumpret_n_per_epoch.emplace_back(0);   // # jumps, return
    meas_jumpret_m_per_epoch.emplace_back(0);   // # mispredicted jumps, return

    meas_notctrl_n_per_epoch.emplace_back(0);   // # non-control transfer instructions
    meas_notctrl_m_per_epoch.emplace_back(0);   // # non-control transfer instructions for which: next_pc != pc + 4

    meas_cycles_on_wrong_path_per_epoch.emplace_back(0);    // cycles_on_wrong_path
}

void bp_t::update_cycles_on_wrong_path(const uint64_t cycles_on_wrong_path)
{
    meas_cycles_on_wrong_path_per_epoch.back() += cycles_on_wrong_path;
}

static double ratio(uint64_t numerator, uint64_t denominator)
{
    return denominator ? static_cast<double>(numerator) / denominator : 0.0;
}

static void print_branch_stats(const char *label, uint64_t branches, uint64_t misses, uint64_t instructions)
{
    printf("%s%10lu %10lu %8.4f%% %8.4f\n", label, branches, misses,
           100 * ratio(misses, branches), 1000 * ratio(misses, instructions));
}

void bp_t::output(const uint64_t num_inst)
{
   const uint64_t meas_conddir_n = std::accumulate(meas_conddir_n_per_epoch.begin(), meas_conddir_n_per_epoch.end(), uint64_t{0});    // # conditional branches
   const uint64_t meas_conddir_m = std::accumulate(meas_conddir_m_per_epoch.begin(), meas_conddir_m_per_epoch.end(), uint64_t{0});    // # mispredicted conditional branches
                                   
   const uint64_t meas_jumpdir_n = std::accumulate(meas_jumpdir_n_per_epoch.begin(), meas_jumpdir_n_per_epoch.end(), uint64_t{0});    // # jumps, direct
                                   
   const uint64_t meas_jumpind_n = std::accumulate(meas_jumpind_n_per_epoch.begin(), meas_jumpind_n_per_epoch.end(), uint64_t{0});    // # jumps, indirect
   const uint64_t meas_jumpind_m = std::accumulate(meas_jumpind_m_per_epoch.begin(), meas_jumpind_m_per_epoch.end(), uint64_t{0});    // # mispredicted jumps, indirect
                                   
   const uint64_t meas_jumpret_n = std::accumulate(meas_jumpret_n_per_epoch.begin(), meas_jumpret_n_per_epoch.end(), uint64_t{0});    // # jumps, return
   const uint64_t meas_jumpret_m = std::accumulate(meas_jumpret_m_per_epoch.begin(), meas_jumpret_m_per_epoch.end(), uint64_t{0});    // # mispredicted jumps, return
                                   
   const uint64_t meas_notctrl_n = std::accumulate(meas_notctrl_n_per_epoch.begin(), meas_notctrl_n_per_epoch.end(), uint64_t{0});    // # non-control transfer instructions
   const uint64_t meas_notctrl_m = std::accumulate(meas_notctrl_m_per_epoch.begin(), meas_notctrl_m_per_epoch.end(), uint64_t{0});    // # non-control transfer instructions for which: next_pc != pc + 4

   //const uint64_t meas_cycles_on_wrong_path = std::accumulate(meas_cycles_on_wrong_path_per_epoch.begin(), meas_cycles_on_wrong_path_per_epoch.end(), uint64_t{0});

   //uint64_t num_misp = (meas_conddir_m + meas_jumpind_m + meas_jumpret_m + meas_notctrl_m);
   printf("\n-----------------------------------------------BRANCH PREDICTION MEASUREMENTS (Full Simulation i.e. Counts Not Reset When Warmup Ends)----------------------------------------------\n");
   printf("Type                   NumBr     MispBr        mr     mpki\n");
   //print_branch_stats("All              ", num_inst, num_misp, num_inst);
   print_branch_stats("CondDirect       ", meas_conddir_n, meas_conddir_m, num_inst);
   print_branch_stats("JumpDirect       ", meas_jumpdir_n, (uint64_t)0, num_inst);
   print_branch_stats("JumpIndirect     ", meas_jumpind_n, meas_jumpind_m, num_inst);
   print_branch_stats("JumpReturn       ", meas_jumpret_n, meas_jumpret_m, num_inst);
   print_branch_stats("Not control      ", meas_notctrl_n, meas_notctrl_m, num_inst);
   printf("------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------\n");
}

namespace {

struct EpochTotals {
    uint64_t instructions = 0, cycles = 0, branches = 0, misses = 0, wrong_path = 0;

    void add(const EpochTotals &other)
    {
        instructions += other.instructions;
        cycles += other.cycles;
        branches += other.branches;
        misses += other.misses;
        wrong_path += other.wrong_path;
    }

    void print() const
    {
        printf("%12lu %12lu %8.4f %10lu %10lu %8.4f %12.4f %8.4f%% %8.4f %10lu %10.4f %10.4f\n",
               instructions, cycles, ratio(instructions, cycles), branches, misses,
               ratio(branches, cycles), ratio(misses, cycles), 100 * ratio(misses, branches),
               1000 * ratio(misses, instructions), wrong_path, ratio(wrong_path, misses),
               1000 * ratio(wrong_path, instructions));
    }
};

} // namespace

void bp_t::output_periodic_info(const std::vector<uint64_t> &instructions,
                                const std::vector<uint64_t> &cycles)
{
    assert(instructions.size() == cycles.size());
    assert(instructions.size() == meas_conddir_n_per_epoch.size());
    const uint64_t total = std::accumulate(instructions.begin(), instructions.end(), uint64_t{0});
    const size_t epochs = total ? instructions.size() : 0;
    const auto epoch = [&](size_t i) {
        return EpochTotals{instructions[i], cycles[i], meas_conddir_n_per_epoch[i],
                           meas_conddir_m_per_epoch[i], meas_cycles_on_wrong_path_per_epoch[i]};
    };
    const char *columns = "       Instr       Cycles      IPC      NumBr     MispBr BrPerCyc MispBrPerCyc        MR     MPKI      CycWP   CycWPAvg   CycWPPKI";
    const char *line = "------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------";
    const auto suffix = [&](const char *label, uint64_t target) {
        EpochTotals result;
        for (size_t i = epochs; i > 0 && result.instructions < target; --i)
            result.add(epoch(i - 1));
        printf("\n-------------------------------------DIRECT CONDITIONAL BRANCH PREDICTION MEASUREMENTS (%s)-------------------------------------\n%s\n", label, columns);
        result.print();
        puts(line);
    };
    suffix("Last 10M instructions", 10000000);
    suffix("Last 25M instructions", 25000000);
    suffix("50 Perc instructions", total / 2 + total % 2);
    suffix("Full Simulation i.e. Counts Not Reset When Warmup Ends", total);

    if (PRINT_PER_EPOCH_STATS) {
        printf("EPOCH COUNT  = %zu\n", epochs);
        printf("\n-------------------------------------------------------------DIRECT CONDITIONAL BRANCH PREDICTION PER EPOCH MEASUREMENTS------------------------------------------------------------\n");
        printf("EPOCH%s\n", columns);
        for (size_t i = 0; i < epochs; ++i) {
            printf("%5zu ", i);
            epoch(i).print();
        }
        puts(line);
    }
}
