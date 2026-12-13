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


#include <stdio.h>
#include <stdlib.h>
#include <inttypes.h>
#include <sstream>
#include <assert.h>
//#include "cbp.h"
#include "value_predictor_interface.h"
#include "trace_reader.h"
#include "fifo.h"
#include "cache.h"
#include "bp.h"
#include "cbp.h"
#include "resource_schedule.h"
#include "uarchsim.h"
#include "operand_readiness.h"
#include "parameters.h"

uarchsim_t::uarchsim_t(bool campaign)
      :L3(L3_SIZE, L3_ASSOC, L3_BLOCKSIZE, L3_LATENCY, (cache_t *)NULL)
      ,L2(L2_SIZE, L2_ASSOC, L2_BLOCKSIZE, L2_LATENCY, &L3)
      ,L1(L1_SIZE, L1_ASSOC, L1_BLOCKSIZE, L1_LATENCY, &L2)
      ,BP()
      ,IC(IC_SIZE, IC_ASSOC, IC_BLOCKSIZE, 0, FETCH_MODEL_ICACHE ? &L2 : nullptr)
{
   assert(WINDOW_SIZE != 0);
   //assert(FETCH_WIDTH);

   //setup logger
   // Set this to "spdlog::level::debug" for verbose debug prints
   spdlog::set_level(spdlog::level::info);
   spdlog::set_pattern("[%l]  %v");

   if (NUM_LDST_LANES) ldst_lanes = std::make_unique<resource_schedule>(NUM_LDST_LANES);
   if (NUM_ALU_LANES) alu_lanes = std::make_unique<resource_schedule>(NUM_ALU_LANES);
   rename.fill(MAX_CYCLE);
   log_events = std::getenv("SIM_EVENT_LOG") != nullptr;
   end_current_begin_new_epoch(true, false, 0);
   L1.enable_pf_tracking();
   L1.set_pf_fill_lru(PF_FILL_LRU_L1);
   L2.set_pf_fill_lru(PF_FILL_LRU_LLC);
   L3.set_pf_fill_lru(PF_FILL_LRU_LLC);
   if (MEM_CYCLES_PER_BLOCK > 0)
   {
      mem_bw = std::make_unique<mem_bandwidth_t>(MEM_CYCLES_PER_BLOCK);
      L3.set_mem_bandwidth(mem_bw.get());
   }
   if (BFETCH_ENABLE || BFETCH_PROJECTED_REG || campaign)
   {
      BFetch::Config c;
      c.predictor = static_cast<LookaheadPredictor>(BFETCH_PRED);
      c.conf_threshold = BFETCH_CONF_THRESHOLD;
      c.max_depth = BFETCH_MAX_DEPTH;
      c.brtc_entries = BFETCH_BRTC_ENTRIES;
      c.mht_entries = BFETCH_MHT_ENTRIES;
      c.lookahead_width = BFETCH_LA_WIDTH;
      c.per_load_filter = BFETCH_FILTER;
      c.filter_init = BFETCH_FILTER_INIT;
      c.filter_threshold = BFETCH_FILTER_THRESHOLD;
      c.probe_phase = BFETCH_PROBE_PHASE;
      c.probe_period = BFETCH_PROBE_PERIOD;
      c.shadow = BFETCH_SHADOW;
      c.training_policy = BFETCH_TRAINING_POLICY;
      if (BFETCH_PROJECTED_REG) {
         c.registers.bfetch = &projector;
      }
      if (BFETCH_PROJECTED_RBIAS) {
         if (!get_core_lookahead()->uses_register_inputs())
            throw std::invalid_argument("projected RBias registers need a predictor that reads registers");
         c.registers.rbias = &projector;
         c.registers.rbias_cleared = BFETCH_PROJECTED_RBIAS == 2;
         get_core_lookahead()->set_cleared_inputs(c.registers.rbias_cleared);
      }
      bfetch.configure(c, (BFETCH_PRED == 2 || BFETCH_SHADOW) ? get_core_lookahead() : nullptr);
   }
}


void uarchsim_t::end_current_begin_new_epoch(const bool first_epoch, const bool last_epoch, const uint64_t epoch_end_cycle)
{
    if(!first_epoch)
    {
        assert(epoch_end_cycle >= last_epoch_end_cycle);
        // update cycles for the previous epoch
        num_cycles_per_epoch.back() = epoch_end_cycle - last_epoch_end_cycle;
    }

    last_epoch_end_cycle = epoch_end_cycle;

    if(!last_epoch)
    {
        // begin new epoch
        num_insts_per_epoch.emplace_back(0);
        num_cycles_per_epoch.emplace_back(0);
        BP.notify_begin_new_epoch();
    }
}

ExecuteInfo uarchsim_t::execution_info(const db_t &inst) const
{
   ExecuteInfo info;
   info.dec_info.insn_class = inst.insn_class;
   for (auto operand : {&inst.A, &inst.B, &inst.C})
      if (operand->valid) info.dec_info.src_reg_info.push_back(operand->log_reg);
   if (inst.D.valid) {
      info.dec_info.dst_reg_info = inst.D.log_reg;
      info.dst_reg_value = inst.D.value;
   }
   if (is_br(inst.insn_class)) info.taken = inst.is_taken;
   info.next_pc = inst.next_pc;
   if (inst.is_load || inst.is_store) {
      info.mem_va = inst.addr;
      info.mem_sz = inst.size;
   }
   return info;
}

PredictionRequest uarchsim_t::value_request(const Op &op) const
{
   PredictionRequest req;
   req.seq_no = op->seq;
   req.pc = op->inst.pc;
   req.piece = op->piece;
   req.is_candidate = VPTracks(VP_TRACK) == VPTracks::ALL || op->inst.is_load;
   // The optional CVP oracle can inspect tags at fetch. A later execution
   // time or future cache residency cannot be predicted by a second scheduler.
   if (VPTracks(VP_TRACK) == VPTracks::LoadsOnlyHitMiss && op->inst.is_load) {
      auto addr = op->inst.addr;
      req.cache_hit = L1.is_resident(addr) ? HitMissInfo::L1DHit :
                      L2.is_resident(addr) ? HitMissInfo::L2Hit :
                      L3.is_resident(addr) ? HitMissInfo::L3Hit : HitMissInfo::Miss;
   }
   return req;
}

void uarchsim_t::observe(const char *event, uint64_t identity) const
{
   if (log_events) fprintf(stderr, "E %s %" PRIu64 " %" PRIu64 "\n", event, cycle, identity);
}

void uarchsim_t::rename_operands(const Op &op)
{
   const auto &inst = op->inst;
   size_t n = 0;
   for_each_source(inst, [&](uint64_t reg) { op->producers[n++] = rename[reg]; });
   // Every sibling reads the entering map. Other registers written by this
   // macro (e.g. post-index base writeback) remain independent results.
   if (inst.D.valid && inst.D.log_reg != RFZERO) {
      const auto reg = inst.D.log_reg;
      assert(reg < RFSIZE);
      for (auto it = macro_destinations.rbegin(); it != macro_destinations.rend(); ++it) {
         if (it->first == reg) {
            op->previous_result_piece = it->second;
            break;
         }
      }
      macro_destinations.emplace_back(reg, op->seq);
   }
   if (inst.is_last_piece) {
      for (auto [reg, seq] : macro_destinations) rename[reg] = seq;
      macro_destinations.clear();
   }
}

void uarchsim_t::step(db_t *inst)
{
   while (cycle < next_fetch || window.size() == WINDOW_SIZE || redirect || squash) next_cycle();
   if (FETCH_MODEL_ICACHE) {
      bool ready = false;
      IC.request(cycle, inst->pc, CacheAccess::Fetch, 0, false, [&](uint64_t) { ready = true; });
      L3.advance(cycle);
      while (!ready) next_cycle();
   }

   if (num_insts_per_epoch.back() == EPOCH_SIZE_INSTS)
      end_current_begin_new_epoch(false, false, cycle);

   Op op = std::make_shared<Operation>();
   op->inst = *inst;
   op->info = execution_info(*inst);
   op->seq = num_uop++;
   op->fetched = cycle;
   op->piece = next_piece;
   next_piece = inst->is_last_piece ? 0 : next_piece + 1;
   rename_operands(op);
   if (VP_ENABLE) {
      auto req = value_request(op);
      const bool eligible = inst->D.valid && inst->D.log_reg != RFFLAGS && req.is_candidate;
      auto pred = VP_PERFECT ? PredictionResult{inst->D.value, true} : getPrediction(req);
      if (!VP_PERFECT)
         speculativeUpdate(op->seq, eligible, eligible && pred.speculate ? (pred.predicted_value == inst->D.value) : 2,
                           inst->pc, inst->next_pc, static_cast<uint8_t>(inst->insn_class), op->piece,
                           inst->A.valid ? inst->A.log_reg : 0xdeadbeef, inst->B.valid ? inst->B.log_reg : 0xdeadbeef,
                           inst->C.valid ? inst->C.log_reg : 0xdeadbeef, inst->D.valid ? inst->D.log_reg : 0xdeadbeef);
      if (eligible && pred.speculate && inst->D.log_reg != RFZERO) {
         op->value_predicted = pred.predicted_value == inst->D.value;
         if (!op->value_predicted) squash = op;
      }
   }
   window.push_back(op);
   decoding.push_back(op);
   waiting.push_back(op);
   if (inst->is_store) {
      unknown_stores.insert(op->seq);
      stores.push_back(op);
   }
   if (inst->is_load && PREFETCHER_ENABLE) prefetcher.lookahead(inst->pc >> 2, cycle);

   observe("FETCH", op->seq);
   notify_instr_fetch(op->seq, op->piece, inst->pc, cycle);
   const bool branch = is_br(inst->insn_class);
   op->mispredicted = BP.predict(op->seq, op->piece, inst->insn_class, inst->pc,
                                  inst->is_taken, inst->next_pc, cycle);
   if (branch) {
      op->pred_taken = !is_cond_br(inst->insn_class) || (inst->is_taken != op->mispredicted);
      if (BP.history_policy() == CoreHistoryPolicy::CbpFetch)
         publish_history(op);
      branches.push_back(op);
      if (BFETCH_ENABLE) {
         bfetch.on_branch_prediction(op->seq, inst->pc, is_cond_br(inst->insn_class), is_uncond_ind_br(inst->insn_class));
         assert(brecs && !brecs->empty() && brecs->front().pc == inst->pc);
         const size_t depth = std::min<size_t>(brecs->size(), std::max<uint64_t>(1, BFETCH_MAX_DEPTH));
         op->trace_context = std::make_shared<std::deque<BranchRecord>>(brecs->begin(), brecs->begin() + depth);
      }
   }
   // A not-taken prediction fetches pc+4. Direction can be wrong even when
   // this is precisely the taken successor. No target is inferred for an
   // actually not-taken branch, whose taken target is absent from the trace.
   const bool correct_fallthrough = is_cond_br(inst->insn_class) && !op->pred_taken &&
                                    inst->is_taken && inst->next_pc == inst->pc + 4;
   if (op->mispredicted && !correct_fallthrough && !PERFECT_BRANCH_PRED) redirect = op;
   num_fetched += inst->is_last_piece;
   num_fetched_branch += branch;
   if ((FETCH_WIDTH && num_fetched >= FETCH_WIDTH) ||
       (FETCH_NUM_BRANCH && num_fetched_branch >= FETCH_NUM_BRANCH) ||
       (FETCH_STOP_AT_INDIRECT && is_uncond_ind_br(inst->insn_class)) ||
       (FETCH_STOP_AT_TAKEN && branch && (PERFECT_BRANCH_PRED ? inst->is_taken : op->pred_taken)))
      next_fetch = cycle + 1;
   num_inst += inst->is_last_piece;
   num_insts_per_epoch.back() += inst->is_last_piece;
}

bool uarchsim_t::producer_ready(uint64_t seq) const
{
   // The trace identifies whole source registers, without lane read masks.
   // Wait for every piece contributing to that register's version. Retirement
   // of a piece implies completion of it and all its older siblings.
   while (seq != MAX_CYCLE && seq >= window.front()->seq) {
      const auto &producer = window.at(seq - window.front()->seq);
      if (!producer->complete && !producer->value_predicted) return false;
      seq = producer->previous_result_piece;
   }
   return true;
}

// Only this issue predicate may compare trace addresses for unknown older stores.
// Unsigned distances implement overlap of nonempty circular byte ranges, even at UINT64_MAX.
bool uarchsim_t::blocked_by_store(const Op &load) const
{
   for (auto seq : unknown_stores) {
      if (seq >= load->seq) break;
      if (memory_policy == MemoryDisambiguation::Conservative) return true;
      const auto &store = window.at(seq - window.front()->seq)->inst;
      if (load->inst.addr - store.addr < store.size || store.addr - load->inst.addr < load->inst.size)
         return true;
   }
   return false;
}

void uarchsim_t::issue_demands()
{
   bool mem_full = false, alu_full = false;
   for (auto it = waiting.begin(); it != waiting.end() && !(mem_full && alu_full);) {
      const Op &op = *it;
      if (cycle - op->fetched < PIPELINE_FILL_LATENCY) break;
      const auto &inst = op->inst;
      bool memory = inst.is_store || inst.is_load;
      auto &full = memory ? mem_full : alu_full;
      if (full || !std::all_of(op->producers.begin(), op->producers.end(),
                               [this](auto seq) { return producer_ready(seq); })
               || (inst.is_load && blocked_by_store(op))) {
         ++it;
         continue;
      }
      auto &lanes = memory ? ldst_lanes : alu_lanes;
      if (lanes && lanes->schedule(cycle, 0) == MAX_CYCLE) {
         full = true;
         ++it;
         continue;
      }
      if (inst.is_load && !unknown_stores.empty() && *unknown_stores.begin() < op->seq)
         ++loads_bypassing_unknown_stores;
      op->issued = cycle;
      observe("ISSUE", op->seq);
      if (memory) agen.push_back(op);
      if (!inst.is_load) {
         uint64_t latency = inst.insn_class == InstClass::fpInstClass ? FP_EXEC_LATENCY :
                            inst.insn_class == InstClass::slowAluInstClass ? SLOW_ALU_EXEC_LATENCY :
                            DEFAULT_EXEC_LATENCY;
         completions[cycle + latency].push_back(op);
      }
      it = waiting.erase(it);
   }
}

std::optional<uint64_t> uarchsim_t::forwarding_store(uint64_t addr, uint64_t load_seq) const
{
   for (auto it = stores.rbegin(); it != stores.rend(); ++it) {
      const auto &store = **it;
      if (store.seq >= load_seq || !store.store_bytes_available) continue;
      // Unsigned distance also handles a store crossing the address-space end.
      if (addr - store.inst.addr < store.inst.size) return store.seq;
   }
   return std::nullopt;
}

void uarchsim_t::address_ready(const Op &op)
{
   const auto &i = op->inst;
   observe("AGEN", op->seq);
   notify_agen_complete(op->seq, op->piece, i.pc, op->info.dec_info, i.addr, i.size, cycle);
   if (i.is_store) {
      op->store_bytes_available = true;
      unknown_stores.erase(op->seq);
   }
   bool misses_sq = false;
   for (uint64_t done = 0; done < i.size;) {
      const uint64_t addr = i.addr + done;
      const uint64_t bytes = std::min(i.size - done, L1_BLOCKSIZE - addr % L1_BLOCKSIZE);
      done += bytes;
      if (i.is_store) {
         if (WRITE_ALLOCATE && !PERFECT_CACHE) {
            ++op->outstanding;
            L1.request(cycle, addr, CacheAccess::Store, 0, false,
                       [op](uint64_t) { --op->outstanding; });
         }
         continue;
      }
      bool needs_data = false;
      for (uint64_t b = 0; b < bytes && (!needs_data || log_events); ++b) {
         const auto source = forwarding_store(addr + b, op->seq);
         needs_data |= !source.has_value();
         if (log_events) {
            if (source) fprintf(stderr, "E LOAD_BYTE %" PRIu64 " %" PRIu64 " %" PRIu64 " store %" PRIu64 "\n",
                                cycle, op->seq, addr + b, *source);
            else fprintf(stderr, "E LOAD_BYTE %" PRIu64 " %" PRIu64 " %" PRIu64 " cache\n", cycle, op->seq, addr + b);
         }
      }
      misses_sq |= needs_data;
      if (needs_data) ++op->outstanding;
      auto ready = [this, op](uint64_t when) {
         if (--op->outstanding == 0)
            completions[std::max(when, op->issued + 2)].push_back(op);
      };
      const bool train = PREFETCHER_ENABLE && addr == i.addr;
      auto lookup = [this, pc=i.pc, addr, bytes, train](bool hit) {
         if (train) prefetcher.train({pc >> 2, addr, bytes, !hit});
      };
      if (!PERFECT_CACHE) {
         L1.request(cycle, addr, needs_data ? CacheAccess::Load : CacheAccess::ForwardedLoad,
                    0, false, needs_data ? cache_t::Ready(ready) : cache_t::Ready{}, lookup);
      } else {
         lookup(true);
      }
   }
   if (i.is_load) {
      ++num_load;
      num_load_sqmiss += misses_sq;
      if (!misses_sq || PERFECT_CACHE) {
         auto latency = misses_sq ? std::max<uint64_t>(1, L1_LATENCY) : 1;
         completions[cycle + latency].push_back(op);
      }
   }
}

void uarchsim_t::publish_history(const Op &op)
{
   const auto &i = op->inst;
   observe("CORE_HISTORY", op->seq);
   BP.resolve_history(op->seq, op->piece, i.pc, i.insn_class, i.is_taken, op->pred_taken, i.next_pc);
}

void uarchsim_t::train_bfetch(const Op &op)
{
   const auto &i = op->inst;
   observe("BF_TRAIN", op->seq);
   bfetch.train_branch(op->seq, i.pc, i.next_pc, i.is_taken, i.insn_class, op->pred_taken);
}

void uarchsim_t::writeback()
{
   auto due = completions.find(cycle);
   if (due == completions.end()) return;
   auto &ops = due->second;
   std::sort(ops.begin(), ops.end(), [](const Op &a, const Op &b) { return a->seq < b->seq; });
   for (const auto &op : ops) {
      assert(!op->complete);
      op->complete = true;
      op->completed_at = cycle;
      if (op == redirect) {
         uint64_t penalty = cycle - op->fetched;
         cycles_on_wrong_path += penalty;
         BP.update_cycles_on_wrong_path(penalty);
         redirect.reset();
      }
      const auto &inst = op->inst;
      if (inst.D.valid)
         projector.record_write(inst.D.log_reg, op->seq, inst.D.value, cycle);
      if (BFETCH_ENABLE && inst.D.valid)
         bfetch.record_write(inst.D.log_reg, op->seq, inst.D.value, cycle);
   }
   while (!branches.empty() && branches.front()->complete) {
      auto op = branches.front();
      branches.pop_front();
      if (BP.history_policy() == CoreHistoryPolicy::ResolvedPrefix)
         publish_history(op);
      if (BFETCH_ENABLE && bfetch.training_policy() == BFetchTrainingPolicy::ResolvedPrefix)
         train_bfetch(op);
   }
   for (const auto &op : ops) {
      observe("COMPLETE", op->seq);
      if (is_cond_br(op->inst.insn_class)) observe("PRED_TRAIN", op->seq);
      notify_instr_execute_resolve(op->seq, op->piece, op->inst.pc, op->pred_taken, op->info, cycle);
   }
   completions.erase(due);
}

void uarchsim_t::retire()
{
   while (!window.empty() && window.front()->complete) {
      auto op = window.front();
      window.pop_front();
      op->retired = true;
      if (op == squash) squash.reset();
      observe("RETIRE", op->seq);
      notify_instr_commit(op->seq, op->piece, op->inst.pc, op->pred_taken, op->info, cycle);
      const auto &i = op->inst;
      if (BFETCH_ENABLE) {
         if (is_br(i.insn_class) && bfetch.training_policy() == BFetchTrainingPolicy::Retirement)
            train_bfetch(op);
         bfetch.on_commit(i.pc, op->info, &block_entry_values, &block_entry_valid);
      }
      if (i.D.valid && i.D.log_reg != RFZERO) {
         committed_reg_values[i.D.log_reg] = i.D.value;
         if (i.D.log_reg < 66)
            committed_reg_valid[i.D.log_reg] = true;
         block_modified_registers.insert(i.D.log_reg);
      }
      if (is_br(i.insn_class)) {
         if (has_leading_branch) {
            uint64_t blk_key = PerBlockDeltaProjector::make_block_key(leading_br_pc, leading_br_target);
            for (uint64_t reg : block_modified_registers) {
               if (block_entry_valid[reg]) {
                  projector.on_block_commit(blk_key, reg, block_entry_values[reg], committed_reg_values[reg]);
               }
            }
         }
         has_leading_branch = true;
         leading_br_pc = i.pc;
         leading_br_target = i.next_pc;
         projector.on_branch_retire(i.pc, i.next_pc, committed_reg_values, committed_reg_valid);
         block_entry_values = committed_reg_values;
         block_entry_valid = committed_reg_valid;
         block_modified_registers.clear();
      }
      if (VP_ENABLE && !VP_PERFECT)
         updatePredictor(op->seq, op->info.mem_va.value_or(0xdeadbeef),
                         op->info.dec_info.dst_reg_info == RFFLAGS ? 0xdeadbeef : op->info.dst_reg_value.value_or(0xdeadbeef),
                         op->completed_at - op->issued);
      if (op->inst.is_last_piece) sample_retirement(op->inst, op->mispredicted);
   }
   while (!stores.empty() && stores.front()->retired && !stores.front()->outstanding)
      stores.pop_front();
}

template<class PF>
void uarchsim_t::issue_prefetches(PF &pf, CacheAccess kind)
{
   Prefetch p;
   while (pf.issue(p, cycle)) {
      if (cycle > pf.last_issue_cycle(p)) {
         pf.drop(p);
         continue;
      }
      if (ldst_lanes && ldst_lanes->schedule(cycle, 0) == MAX_CYCLE) {
         pf.put_back(p);
         break;
      }
      observe(kind == CacheAccess::Stride ? "STRIDE" : "BFETCH", p.address);
      L1.request(cycle, p.address, kind, p.pc, p.probe);
      ++stat_pfs_issued_to_mem;
   }
}

void uarchsim_t::deliver_feedback()
{
   for (const auto &f : L1.take_pf_feedback()) {
      assert(f.cycle <= cycle);
      bfetch.filter_feedback(f.pc, f.useful, f.probe, cycle);
   }
}

void uarchsim_t::next_cycle()
{
   ++cycle;
   num_fetched = num_fetched_branch = 0;
   if (ldst_lanes) ldst_lanes->advance_base_cycle(cycle);
   if (alu_lanes) alu_lanes->advance_base_cycle(cycle);
   L3.advance(cycle);
   while (!agen.empty()) {
      address_ready(agen.front());
      agen.pop_front();
   }
   L3.advance(cycle);
   writeback();
   retire();
   if (BFETCH_ENABLE) {
      deliver_feedback();
      bfetch.tick(cycle);
   }
   while (!decoding.empty() && cycle - decoding.front()->fetched >= DQ_LATENCY) {
      auto op = decoding.front();
      decoding.pop_front();
      observe("DECODE", op->seq);
      notify_instr_decode(op->seq, op->piece, op->inst.pc, op->info.dec_info, cycle);
      if (op->inst.D.valid && op->inst.D.log_reg != RFZERO)
         projector.on_instr_decode(op->inst.D.log_reg, op->seq);
      if (is_br(op->inst.insn_class))
         projector.on_branch_decode_pre();
      if (op->trace_context) {
         bfetch.on_branch_decode(std::move(op->trace_context), cycle);
      }
      if (is_br(op->inst.insn_class))
         projector.on_branch_decode_post(op->inst.pc, op->pred_taken);
   }
   issue_demands();
   if (PREFETCHER_ENABLE) issue_prefetches(prefetcher, CacheAccess::Stride);
   if (BFETCH_ENABLE) issue_prefetches(bfetch, CacheAccess::BFetch);
   L3.advance(cycle);
}

void uarchsim_t::finish()
{
   while (!window.empty()) next_cycle();
}


#define KILOBYTE    (1<<10)
#define MEGABYTE    (1<<20)
#define SCALED_SIZE(size)   ((size) >= MEGABYTE ? (size)/MEGABYTE : ((size) >= KILOBYTE ? (size)/KILOBYTE : (size)))
#define SCALED_UNIT(size)   ((size) >= MEGABYTE ? "MB" : ((size) >= KILOBYTE ? "KB" : "B"))


void uarchsim_t::output() 
{
   end_current_begin_new_epoch(false/*first_epoch*/, true/*last_epoch*/, cycle);
   //auto get_track_name = [] (uint64_t track){
   //   static std::string track_names [] = {
   //      "ALL",
   //      "LoadsOnly",
   //      "LoadsOnlyHitMiss",
   //   };
   //   //return track_names[static_cast<std::underlying_type<VPTracks>::type>(t)].c_str();
   //   return track_names[track].c_str();
   //};
   //printf("VP_ENABLE = %d\n", (VP_ENABLE ? 1 : 0));
   //printf("VP_PERFECT = %s\n", (VP_ENABLE ? (VP_PERFECT ? "1" : "0") : "n/a"));
   //printf("VP_TRACK = %s\n", (VP_ENABLE ? get_track_name(VP_TRACK) : "n/a"));
   printf("EPOCH_SIZE_INSTS = %lu\n", EPOCH_SIZE_INSTS);
   printf("WINDOW_SIZE = %lu\n", WINDOW_SIZE);
   printf("FETCH_WIDTH = %lu\n", FETCH_WIDTH);
   printf("FETCH_NUM_BRANCH = %lu\n", FETCH_NUM_BRANCH);
   printf("FETCH_STOP_AT_INDIRECT = %s\n", (FETCH_STOP_AT_INDIRECT ? "1" : "0"));
   printf("FETCH_STOP_AT_TAKEN = %s\n", (FETCH_STOP_AT_TAKEN ? "1" : "0"));
   printf("FETCH_MODEL_ICACHE = %s\n", (FETCH_MODEL_ICACHE ? "1" : "0"));
   printf("PERFECT_BRANCH_PRED = %s\n", (PERFECT_BRANCH_PRED ? "1" : "0"));
   printf("PERFECT_INDIRECT_PRED = %s\n", (PERFECT_INDIRECT_PRED ? "1" : "0"));
   printf("PIPELINE_FILL_LATENCY = %lu\n", PIPELINE_FILL_LATENCY);
   printf("NUM_LDST_LANES = %lu%s", NUM_LDST_LANES, ((NUM_LDST_LANES > 0) ? "\n" : " (unbounded)\n"));
   printf("NUM_ALU_LANES = %lu%s", NUM_ALU_LANES, ((NUM_ALU_LANES > 0) ? "\n" : " (unbounded)\n"));
   //BP.output();
   printf("MEMORY HIERARCHY CONFIGURATION---------------------\n");
   printf("STRIDE Prefetcher = %s\n", PREFETCHER_ENABLE ? "1" : "0");
   printf("BFETCH = %s\n", BFETCH_ENABLE ? "1" : "0");
   printf("Prefetch fills inserted at LRU: L1D %s, L2/L3 %s\n", PF_FILL_LRU_L1 ? "yes" : "no", PF_FILL_LRU_LLC ? "yes" : "no");
   printf("PERFECT_CACHE = %s\n", (PERFECT_CACHE ? "1" : "0"));
   printf("WRITE_ALLOCATE = %s\n", (WRITE_ALLOCATE ? "1" : "0"));
   printf("Within-pipeline factors:\n");
   printf("\tAGEN latency = 1 cycle\n");
   printf("MEMORY_DISAMBIGUATION = %s\n", memory_disambiguation().data());
   printf("Loads issued with an unresolved older store = %" PRIu64 "\n", loads_bypassing_unknown_stores);
   printf("\tSQ: forward available older buffered bytes at AGEN, return one cycle later.\n");
   printf("\tStore write-allocate at AGEN; release after retirement and allocation in store order.\n");
   printf("Terminal buffered stores = %zu\n", stores.size());
   if (FETCH_MODEL_ICACHE) {
      printf("I$: %lu %s, %lu-way set-assoc., %luB block size\n",
         SCALED_SIZE(IC_SIZE), SCALED_UNIT(IC_SIZE), IC_ASSOC, IC_BLOCKSIZE);
   }
   printf("L1$: %lu %s, %lu-way set-assoc., %luB block size, %lu-cycle search latency\n",
      SCALED_SIZE(L1_SIZE), SCALED_UNIT(L1_SIZE), L1_ASSOC, L1_BLOCKSIZE, L1_LATENCY);
   printf("L2$: %lu %s, %lu-way set-assoc., %luB block size, %lu-cycle search latency\n",
      SCALED_SIZE(L2_SIZE), SCALED_UNIT(L2_SIZE), L2_ASSOC, L2_BLOCKSIZE, L2_LATENCY);
   printf("L3$: %lu %s, %lu-way set-assoc., %luB block size, %lu-cycle search latency\n",
      SCALED_SIZE(L3_SIZE), SCALED_UNIT(L3_SIZE), L3_ASSOC, L3_BLOCKSIZE, L3_LATENCY);
   printf("Main Memory: %lu-cycle fixed search time\n", MAIN_MEMORY_LATENCY);
   if (mem_bw)
      printf("Main Memory bandwidth: one L3 block every %lu cycles\n", MEM_CYCLES_PER_BLOCK);
   else
      printf("Main Memory bandwidth: unlimited\n");
   printf("---------------------------STORE QUEUE MEASUREMENTS (Full Simulation i.e. Counts Not Reset When Warmup Ends)---------------------------\n");
   printf("Number of loads: %lu\n", num_load);
   printf("Number of loads that miss in SQ: %lu (%.2f%%)\n", num_load_sqmiss, num_load ? 100.0*num_load_sqmiss/num_load : 0.0);
   printf("Number of PFs issued to the memory system %lu\n", stat_pfs_issued_to_mem);
   printf("---------------------------------------------------------------------------------------------------------------------------------------\n");
   printf("------------------------MEMORY HIERARCHY MEASUREMENTS (Full Simulation i.e. Counts Not Reset When Warmup Ends)-------------------------\n");
   if (FETCH_MODEL_ICACHE) {
      printf("I$:\n"); IC.stats();
   }
   printf("L1$:\n"); L1.stats();
   printf("L2$:\n"); L2.stats();
   printf("L3$:\n"); L3.stats();
   if (mem_bw)
      printf("Memory requests: %lu, avg bandwidth queueing delay: %.2f cycles\n", mem_bw->requests,
             mem_bw->requests ? (double)mem_bw->queued_cycles / mem_bw->requests : 0.0);
   printf("---------------------------------------------------------------------------------------------------------------------------------------\n");
   printf("----------------------------------------------Prefetcher (Full Simulation i.e. No Warmup)----------------------------------------------\n");
   prefetcher.print_stats();
   printf("---------------------------------------------------------------------------------------------------------------------------------------\n");
   if (BFETCH_ENABLE)
   {
      printf("-----------------------------------------------B-Fetch (Full Simulation i.e. No Warmup)------------------------------------------------\n");
      bfetch.print_stats();
      printf("---------------------------------------------------------------------------------------------------------------------------------------\n");
   }
   printf("\n-------------------------------ILP LIMIT STUDY (Full Simulation i.e. Counts Not Reset When Warmup Ends)--------------------------------\n");
   printf("instructions = %lu\n", num_inst);
   printf("cycles       = %lu\n", cycle);
   printf("CycWP        = %lu\n", cycles_on_wrong_path);
   printf("IPC          = %.4f\n", (cycle ? (double)num_inst/cycle : 0.0));
   printf("\n---------------------------------------------------------------------------------------------------------------------------------------\n");
   // Branch Prediction Measurements
   BP.output(num_inst);
   BP.output_periodic_info(num_insts_per_epoch, num_cycles_per_epoch);
}
