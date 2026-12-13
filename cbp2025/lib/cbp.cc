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
#include <assert.h>
#include <string.h>
#include <array>
#include <charconv>
#include <climits>
#include <cmath>
#include "cbp.h"
#include "trace_reader.h"
#include "fifo.h"
#include "cache.h"
#include "bp.h"
#include "resource_schedule.h"
#include "uarchsim.h"
#include "parameters.h"
#include "campaign.h"
#include "predictor_policy.h"

uarchsim_t *sim;

namespace {

[[noreturn]] void invalid(const std::string &parameter, const std::string &value)
{
   fprintf(stderr, "Invalid %s '%s'.\n", parameter.c_str(), value.c_str());
   exit(EXIT_FAILURE);
}

uint64_t decimal(const std::string &name, const std::string &s,
                 uint64_t low = 0, uint64_t high = UINT64_MAX)
{
   uint64_t value = 0;
   const char *end = s.data() + s.size();
   const auto result = std::from_chars(s.data(), end, value);
   if (result.ec != std::errc{} || result.ptr != end || value < low || value > high)
      invalid(name, s);
   return value;
}

std::vector<std::string> fields(const std::string &text)
{
   std::vector<std::string> result;
   size_t start = 0;
   while (true) {
      size_t end = text.find(',', start);
      result.push_back(text.substr(start, end - start));
      if (end == std::string::npos) return result;
      start = end + 1;
   }
}

void knobs(const std::string &text)
{
   for (const auto &kv : fields(text)) {
      size_t eq = kv.find('=');
      std::string key = kv.substr(0, eq);
      std::string value = eq == std::string::npos ? "" : kv.substr(eq + 1);
      if (key == "probe") BFETCH_PROBE_PERIOD = decimal("B-Fetch probe interval", value);
      else if (key == "brtc") BFETCH_BRTC_ENTRIES = decimal(key, value, 1, INT_MAX);
      else if (key == "mht") BFETCH_MHT_ENTRIES = decimal(key, value, 1, INT_MAX);
      else if (key == "width") BFETCH_LA_WIDTH = decimal(key, value, 1, INT_MAX);
      else if (key == "filter") BFETCH_FILTER = decimal(key, value, 0, 1);
      else if (key == "filterinit") BFETCH_FILTER_INIT = decimal(key, value, 0, 7);
      else if (key == "filterthr") BFETCH_FILTER_THRESHOLD = decimal(key, value, 0, INT_MAX);
      else if (key == "shadow") BFETCH_SHADOW = decimal(key, value, 0, 2);
      else if (key == "projected_reg") BFETCH_PROJECTED_REG = decimal(key, value, 0, 1);
      else if (key == "projected_rbias") BFETCH_PROJECTED_RBIAS = decimal(key, value, 0, 2);
      else if (key == "l1pflru") PF_FILL_LRU_L1 = decimal(key, value, 0, 1);
      else if (key == "llcpflru") PF_FILL_LRU_LLC = decimal(key, value, 0, 1);
      else invalid("B-Fetch knob", kv);
   }
}

void cache_geometry(const std::string &option, const std::vector<std::string> &args, size_t i,
                    uint64_t &size, uint64_t &assoc, uint64_t &block)
{
   size = uint64_t{1} << decimal(option + " size exponent", args[i], 0, 63);
   assoc = decimal(option + " associativity", args[i+1], 1);
   block = decimal(option + " block size", args[i+2], 1);
   // A power-of-two capacity split into power-of-two sets and lines requires
   // a power-of-two way count. Divide first to avoid overflowing the product.
   if ((block & (block - 1)) || (assoc & (assoc - 1)) || assoc > size / block)
      invalid(option + " cache geometry", args[i] + "," + args[i+1] + "," + args[i+2]);
}

}  // namespace

int parseargs(int argc, char **argv)
{
   int i = 1;
   while (i < argc && argv[i][0] == '-') {
      const std::string option = argv[i++];
      if (option == "-d") { PERFECT_CACHE = true; continue; }
      if (option == "-b") { PERFECT_BRANCH_PRED = true; continue; }
      if (option == "-P") { PREFETCHER_ENABLE = true; continue; }
      if (option == "-N") { PREFETCHER_ENABLE = false; continue; }
      if (i == argc) invalid(option + " missing argument", "");
      const std::string arg = argv[i++];
      if (option == "--core-history") CORE_HISTORY_POLICY = core_history_policy(arg);
      else if (option == "--bfetch-training") BFETCH_TRAINING_POLICY = bfetch_training_policy(arg);
      else if (option == "-W") MEM_CYCLES_PER_BLOCK = decimal(option, arg, 0, UINT32_MAX);
      else if (option == "-L") BFETCH_MAX_DEPTH = decimal(option, arg, 0, BFetch::MAX_DEPTH_LIMIT);
      else if (option == "--memory-disambiguation") {
         auto policy = parse_memory_disambiguation(arg);
         if (!policy) invalid(option, arg);
         MEMORY_DISAMBIGUATION = *policy;
      }
      else if (option == "-M") NUM_LDST_LANES = decimal(option, arg);
      else if (option == "-A") NUM_ALU_LANES = decimal(option, arg);
      else if (option == "-E") { EPOCH_SIZE_INSTS = decimal(option, arg, 1); PRINT_PER_EPOCH_STATS = true; }
      else if (option == "-w") WINDOW_SIZE = decimal(option, arg, 1);
      else if (option == "-B") {
         if (arg == "oracle") BFETCH_PRED = 0;
         else if (arg == "tournament") BFETCH_PRED = 1;
         else if (arg == "core") BFETCH_PRED = 2;
         else invalid(option, arg);
         BFETCH_ENABLE = true;
      } else if (option == "-C") {
         const char *end = arg.data() + arg.size();
         auto result = std::from_chars(arg.data(), end, BFETCH_CONF_THRESHOLD);
         if (result.ec != std::errc{} || result.ptr != end || !std::isfinite(BFETCH_CONF_THRESHOLD)
             || BFETCH_CONF_THRESHOLD < 0 || BFETCH_CONF_THRESHOLD > 1) invalid(option, arg);
      } else if (option == "-K") knobs(arg);
      else if (option == "-F") {
         const auto f = fields(arg);
         if (f.size() != 5) invalid(option, arg);
         FETCH_WIDTH = decimal(option, f[0]);
         FETCH_NUM_BRANCH = decimal(option, f[1]);
         FETCH_STOP_AT_INDIRECT = decimal(option, f[2], 0, 1);
         FETCH_STOP_AT_TAKEN = decimal(option, f[3], 0, 1);
         FETCH_MODEL_ICACHE = decimal(option, f[4], 0, 1);
      } else if (option == "-I") {
         const auto f = fields(arg);
         if (f.size() != 3) invalid(option, arg);
         cache_geometry(option, f, 0, IC_SIZE, IC_ASSOC, IC_BLOCKSIZE);
      } else if (option == "-D") {
         const auto f = fields(arg);
         if (f.size() != 13) invalid(option, arg);
         cache_geometry(option, f, 0, L1_SIZE, L1_ASSOC, L1_BLOCKSIZE);
         cache_geometry(option, f, 4, L2_SIZE, L2_ASSOC, L2_BLOCKSIZE);
         cache_geometry(option, f, 8, L3_SIZE, L3_ASSOC, L3_BLOCKSIZE);
         L1_LATENCY = decimal(option, f[3], 0, UINT32_MAX);
         L2_LATENCY = decimal(option, f[7], 0, UINT32_MAX);
         L3_LATENCY = decimal(option, f[11], 0, UINT32_MAX);
         MAIN_MEMORY_LATENCY = decimal(option, f[12], 0, UINT32_MAX);
      } else invalid("simulator option", option);
   }
   if (i < argc) {
      if (i + 1 != argc) invalid("trailing argument", argv[i+1]);
      if ((BFETCH_ENABLE || PREFETCHER_ENABLE) && L1_BLOCKSIZE != 64)
         invalid("L1 block size for 64-byte prefetcher", std::to_string(L1_BLOCKSIZE));
      if (L2_BLOCKSIZE < L1_BLOCKSIZE || (FETCH_MODEL_ICACHE && L2_BLOCKSIZE < IC_BLOCKSIZE)
          || L3_BLOCKSIZE < L2_BLOCKSIZE)
         invalid("cache geometry", "a lower-level block must cover an upper-level fill");
      if (BFETCH_SHADOW && (!BFETCH_ENABLE || BFETCH_PRED != 0))
         invalid("shadow mode", "requires oracle lookahead");
      if (BFETCH_PROJECTED_RBIAS && (!BFETCH_ENABLE || (BFETCH_PRED != 2 && BFETCH_SHADOW != 1)))
         invalid("projected RBias registers", "require the core lookahead or shadow mode 1");
      validate_predictor_policies(CORE_HISTORY_POLICY, BFETCH_ENABLE, BFETCH_PRED == 2, BFETCH_SHADOW != 0);
      return i;
   } else {
     printf("usage:\t%s\n"
             //"\t[optional: -v to enable value prediction]\n", 
             //"\t[optional: -p to enable perfect value prediction (if -v also specified)]\n",
             "\t[optional: -d to enable perfect data cache]\n"
             "\t[optional: -b to enable perfect branch prediction (all branch types)]\n"
             // "\t[optional: -i to enable perfect indirect-branch prediction]\n"
             "\t[optional: -P to enable stride prefetcher in L1D (on by default)]\n"
             "\t[optional: -N to disable the stride prefetcher]\n"
             "\t[optional: -W <cycles> main memory bandwidth, one L3 block transfer per <cycles>, default unlimited]\n"
             "\t[optional: --memory-disambiguation <conservative|ideal_disjoint>, legacy default conservative]\n"
             "\t[optional: -B <oracle|tournament|core> to enable B-Fetch with that lookahead predictor]\n"
             "\t[optional: -C <threshold> B-Fetch path confidence threshold, default 0.75]\n"
             "\t[optional: -L <branches> B-Fetch maximum lookahead depth, default 32]\n"
             "\t[optional: -K brtc=<n>,mht=<n>,width=<n>,filter=<0|1>,filterinit=<n>,filterthr=<n>,probe=<n>,shadow=<0|1|2>,projected_reg=<0|1>,projected_rbias=<0|1|2>,l1pflru=<0|1>,llcpflru=<0|1>\n"
             "\t           B-Fetch table sizes, lookahead branches per cycle, per-load filter and its initial counter value,\n"
             "\t           whether projected register values feed B-Fetch's addresses and RUNLTS's RBias in the lookahead,\n"
             "\t           where 2 gives RBias no value for a register the lookahead path may have changed,\n"
             "\t           and whether prefetched blocks are inserted at LRU in the L1D and in the L2/L3]\n"
             // "\t[optional: -f <pipeline_fill_latency>]\n"
             "\t[optional: -M <num_ldst_lanes>\n"
             "\t[optional: -A <num_alu_lanes>\n"
             "\t[optional: -F <fetch_width>,<fetch_num_branch>,<fetch_stop_at_indirect>,<fetch_stop_at_taken>,<fetch_model_icache>]\n"
             "\t[optional: -I <log2_ic_size>,<ic_assoc>,<ic_blocksize>]\n"
             "\t[optional: -D <log2_L1_size>,<L1_assoc>,<L1_blocksize>,<L1_latency>,<log2_L2_size>,<L2_assoc>,<L2_blocksize>,<L2_latency>,<log2_L3_size>,<L3_assoc>,<L3_blocksize>,<L3_latency>,<main_memory_latency>]\n"
             "\t[optional: -w <window_size>]\n"
             "\t[optional: -E <epoch_size_insts> to enable dumping per-epoch conditional branch info\n"
             "\t[REQUIRED: .gz trace file]\n", argv[0]);
     exit(EXIT_FAILURE);
  }
}

static int simulate(int argc, char **argv)
{
  std::unique_ptr<Campaign> campaign;
  std::unique_ptr<TraceReader> input;
  if (argc > 1 && std::string_view(argv[1]) == "--campaign-input") {
     campaign = std::make_unique<Campaign>(argc, argv);
     input = std::make_unique<TraceReader>(campaign->trace());
  } else {
     int i = parseargs(argc, argv);
     input = std::make_unique<TraceReader>(argv[i]);
  }
  TraceReader &reader = *input;
  auto model = std::make_unique<uarchsim_t>(campaign != nullptr);
  sim = model.get();
  beginCondDirPredictor();
  if (campaign) {
     sim->begin_measurement(campaign->warmup(), campaign->instructions());
     campaign->check_settings(*sim);
  }

  // With B-Fetch on, read the trace ahead of the simulated instruction so that brecs holds the
  // next branch to be simulated and enough true branches after it for the oracle lookahead and
  // for checking every lookahead against the real path. Timing is unaffected.
  std::deque<std::unique_ptr<db_t>> ahead;
  std::deque<BranchRecord> brecs;
  std::array<bool, 65> loaded{};   // registers whose value a load since the last branch decides
  const size_t branches_needed = BFETCH_ENABLE ? (BFETCH_MAX_DEPTH + 2) : 0;
  bool trace_done = false;
  auto refill = [&]() {
     while (!trace_done && (ahead.empty() || brecs.size() < branches_needed))
     {
        db_t *next = reader.get_inst();
        if (next == nullptr) { trace_done = true; break; }
        ahead.emplace_back(next);
        if (!BFETCH_ENABLE) continue;
        if (is_br(next->insn_class))
        {
           BranchRecord r;
           r.pc = next->pc;
           r.next_pc = next->next_pc;
           r.taken = next->is_taken;
           r.cond = is_cond_br(next->insn_class);
           r.indirect = is_uncond_ind_br(next->insn_class);
           brecs.push_back(std::move(r));
           loaded.fill(false);
        }
        else if (next->is_load && !brecs.empty())
           brecs.back().loads.emplace_back(next->pc, next->addr);
        // Shadow scoring with true or projected registers needs the values written between
        // branches, a branch's own write included, since it lands after the branch is predicted.
        if ((BFETCH_SHADOW == 2 || (BFETCH_SHADOW && BFETCH_PROJECTED_RBIAS)) && next->D.valid && !brecs.empty())
        {
           bool by_load = next->is_load;
           for (const auto *source : {&next->A, &next->B, &next->C})
              by_load |= source->valid && source->log_reg < loaded.size() && loaded[source->log_reg];
           if (next->D.log_reg < loaded.size()) loaded[next->D.log_reg] = by_load;
           brecs.back().writes.emplace_back(next->D.log_reg, next->D.value, by_load);
        }
     }
  };
  sim->set_branch_records(&brecs);
  refill();
  while (!ahead.empty()) {
      const auto inst = std::move(ahead.front());
      ahead.pop_front();
      sim->step(inst.get());
      if (BFETCH_ENABLE && is_br(inst->insn_class)) brecs.pop_front();
      refill();
  }

  sim->finish();
  endPredictor();
  endCondDirPredictor();
  if (campaign) campaign->emit(*sim, reader.nInstr);
  else sim->output();
  return EXIT_SUCCESS;
}

int main(int argc, char **argv) {
  try {
     return simulate(argc, argv);
  } catch (const std::exception &error) {
     fprintf(stderr, "Simulation failed: %s\n", error.what());
     return EXIT_FAILURE;
  }
}
