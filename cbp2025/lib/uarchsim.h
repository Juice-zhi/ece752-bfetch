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


#pragma once

#include <array>
#include <deque>
#include <list>
#include <map>
#include <memory>
#include <set>
#include "spdlog/spdlog.h"
#include "spdlog/fmt/ostr.h"
#include "value_predictor_interface.h"
#include "stride_prefetcher.h"
#include "bfetch.h"
#include "projected_registers.h"
#include "parameters.h"

constexpr size_t RFSIZE = 66;
constexpr uint64_t RFFLAGS = 64;
constexpr uint64_t RFZERO = 65;

class uarchsim_t {
    using Counters = std::map<std::string, uint64_t>;
    struct Boundary { Counters cumulative, inventory; };
    std::optional<Boundary> start_boundary, end_boundary;
    uint64_t warmup_limit = 0, measurement_end = 0;
    uint64_t retired_macros = 0, retired_conditional = 0, retired_conditional_misses = 0;
    Boundary sample_boundary() const;
    void sample_retirement(const db_t &inst, bool missed);
    // Each source identifies the producing macro and its contributing result pieces.
    struct Operation {
        db_t inst;
        ExecuteInfo info;
        uint64_t seq, fetched, issued = MAX_CYCLE, completed_at = MAX_CYCLE;
        uint8_t piece;
        uint64_t previous_result_piece = MAX_CYCLE;
        std::array<uint64_t, 3> producers{MAX_CYCLE, MAX_CYCLE, MAX_CYCLE};
        bool value_predicted = false, complete = false, retired = false;
        bool pred_taken = false, mispredicted = false;
        bool store_bytes_available = false;
        size_t outstanding = 0;
        std::shared_ptr<const std::deque<BranchRecord>> trace_context;
    };
    using Op = std::shared_ptr<Operation>;
    std::deque<Op> window, decoding, branches, stores;
    std::set<uint64_t> unknown_stores;
    const MemoryDisambiguation memory_policy = MEMORY_DISAMBIGUATION;
    uint64_t loads_bypassing_unknown_stores = 0;
    std::list<Op> waiting;
    std::deque<Op> agen;
    std::map<uint64_t, std::vector<Op>> completions;
    std::array<uint64_t, RFSIZE> rename;
    std::vector<std::pair<uint64_t, uint64_t>> macro_destinations; // (register, piece sequence)
    std::unique_ptr<resource_schedule> alu_lanes, ldst_lanes;
    std::unique_ptr<mem_bandwidth_t> mem_bw;
    cache_t L3, L2, L1;
    bp_t BP;
    cache_t IC;
    StridePrefetcher prefetcher;
    BFetch bfetch;
    PerBlockDeltaProjector projector;
    std::array<uint64_t, RFSIZE> committed_reg_values{};
    std::array<uint64_t, RFSIZE> block_entry_values{};
    std::array<bool, 66> committed_reg_valid{};
    std::array<bool, 66> block_entry_valid{};
    std::set<uint64_t> block_modified_registers;
    bool has_leading_branch = false;
    uint64_t leading_br_pc = 0, leading_br_target = 0;
    std::deque<BranchRecord> *brecs = nullptr;
    uint64_t cycle = 0, next_fetch = 0, num_fetched = 0, num_fetched_branch = 0;
    uint8_t next_piece = 0;
    Op redirect, squash;
    bool log_events = false;
    uint64_t num_inst = 0, num_uop = 0, num_load = 0, num_load_sqmiss = 0;
    uint64_t cycles_on_wrong_path = 0, stat_pfs_issued_to_mem = 0;
    uint64_t last_epoch_end_cycle = 0;
    std::vector<uint64_t> num_insts_per_epoch, num_cycles_per_epoch;

    void next_cycle();
    void address_ready(const Op &op);
    bool blocked_by_store(const Op &load) const;
    std::optional<uint64_t> forwarding_store(uint64_t address, uint64_t load_seq) const;
    void issue_demands();
    void retire();
    void publish_history(const Op &op);
    void train_bfetch(const Op &op);
    void writeback();
    void deliver_feedback();
    void rename_operands(const Op &op);
    bool producer_ready(uint64_t seq) const;
    template<class PF> void issue_prefetches(PF &pf, CacheAccess kind);
    void observe(const char *event, uint64_t identity) const;
    void end_current_begin_new_epoch(bool first, bool last, uint64_t end);
    ExecuteInfo execution_info(const db_t &inst) const;
    PredictionRequest value_request(const Op &op) const;
public:
    explicit uarchsim_t(bool campaign = false);
    void begin_measurement(uint64_t warmup, uint64_t total);
    Counters measured_metrics() const;
    Counters measurement_window() const;
    uint64_t retired_macroinstructions() const { return retired_macros; }
    BFetch::Config bfetch_configuration() const { return bfetch.configuration(); }
    std::map<std::string, Counters> cache_geometry() const;
    uint64_t ldst_width() const { return ldst_lanes ? ldst_lanes->lane_count() : 0; }
    uint64_t alu_width() const { return alu_lanes ? alu_lanes->lane_count() : 0; }
    uint64_t bandwidth_period() const { return mem_bw ? mem_bw->cycles_per_block() : 0; }
    bool l1_prefetch_lru() const { return L1.prefetch_fill_lru(); }
    bool llc_prefetch_lru() const { return L3.prefetch_fill_lru(); }
    const char *core_history_policy() const { return policy_name(BP.history_policy()); }
    const char *bfetch_training_policy() const { return policy_name(bfetch.training_policy()); }
    const char *prefetch_mode() const;
    bool perfect_core_prediction() const { return PERFECT_BRANCH_PRED; }
    std::string_view memory_disambiguation() const {
        return memory_policy == MemoryDisambiguation::IdealDisjoint ? "ideal_disjoint" : "conservative";
    }
    void step(db_t *inst);
    void finish();
    void output();
    uint64_t get_current_fetch_cycle() const { return cycle; }
    void set_branch_records(std::deque<BranchRecord> *r) { brecs = r; }
};
