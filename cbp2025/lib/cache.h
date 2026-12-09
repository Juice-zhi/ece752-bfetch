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

#include <cstdint>
#include <functional>
#include <memory>
#include <unordered_map>
#include <vector>

// One transfer start in each aligned bucket. LLC arrivals are chronological.
class mem_bandwidth_t {
    uint64_t period;
    uint64_t next_slot = 0;
public:
    uint64_t requests = 0, queued_cycles = 0;
    uint64_t cycles_per_block() const { return period; }
    explicit mem_bandwidth_t(uint64_t cycles_per_block);
    uint64_t reserve(uint64_t cycle);
};

enum class CacheAccess { Fetch, Load, ForwardedLoad, Store, Stride, BFetch };

struct PrefetchFeedback {
    uint64_t pc;
    bool useful, probe;
    uint64_t cycle, issue_cycle, address;
    CacheAccess touch;  // demand kind for use, incoming fill kind for eviction
};

class cache_t {
public:
    using Ready = std::function<void(uint64_t)>;
    using Lookup = std::function<void(bool)>;  // true on resident tag hit

    cache_t(uint64_t size, uint64_t assoc, uint64_t blocksize, uint64_t latency, cache_t *next);
    cache_t(const cache_t &) = delete;
    cache_t &operator=(const cache_t &) = delete;
    void request(uint64_t cycle, uint64_t address, CacheAccess kind, uint64_t pc = 0,
                 bool probe = false, Ready ready = {}, Lookup lookup = {});
    void advance(uint64_t through);
    uint64_t next_event_cycle() const;
    bool is_resident(uint64_t address) const;
    void stats() const;
    struct Geometry { uint64_t bytes, ways, block_bytes, latency_cycles; };
    Geometry geometry() const { return {lines.size() * blocksize, assoc, blocksize, latency}; }
    bool prefetch_fill_lru() const { return pf_fill_lru; }
    uint64_t buffered_probe_feedback() const;
    void enable_pf_tracking() { track_pf = true; }
    void set_mem_bandwidth(mem_bandwidth_t *bw) { mem_bw = bw; }
    void set_pf_fill_lru(bool lru) { pf_fill_lru = lru; }
    std::vector<PrefetchFeedback> take_pf_feedback();

    struct Counts {
        uint64_t accesses = 0, pf_accesses = 0, misses = 0, pf_misses = 0;
        uint64_t merges = 0, pf_merges = 0;
        uint64_t pf_useful = 0, pf_late = 0, pf_useless = 0, pf_redundant = 0;
        uint64_t first_load = 0, first_store = 0, first_forwarded = 0;
        uint64_t data_timely = 0, data_late = 0;
        uint64_t probe_first_load = 0, probe_first_store = 0, probe_first_forwarded = 0;
        uint64_t probe_data_timely = 0, probe_data_late = 0;
        uint64_t memory_requests = 0, memory_read_bytes = 0, memory_wait_cycles = 0;
        uint64_t probe_redundant = 0, probe_mem_requests = 0, probe_mem_wait = 0;
        uint64_t demand_completed = 0, demand_lat_sum = 0, pending_lookups = 0, probe_pending_lookups = 0;
    };
    const Counts &counts() const { return count; }
    size_t pending_fills() const { return pending.size(); }
    uint64_t untouched_probes(bool resident) const;

private:
    struct Request {
        uint64_t cycle, address;
        CacheAccess kind;
        uint64_t pc;
        bool probe;
    };
    struct Owner {
        Request first{};
        bool touched = false;
        bool data_claimed = false;
    };
    struct Line {
        uint64_t block = 0;
        size_t rank = 0;  // 0 is MRU
        bool valid = false;
        Owner owner;
    };
    struct Pending {
        Owner owner;
        std::vector<Ready> waiters;
        bool merged_demand = false;
    };
    struct Timeline;
    std::shared_ptr<Timeline> events;
    cache_t *next_level;
    unsigned level;
    uint64_t blocksize, assoc, set_count, latency;
    std::vector<Line> lines;
    std::unordered_map<uint64_t, Pending> pending;
    mem_bandwidth_t *mem_bw = nullptr;
    bool pf_fill_lru = false, track_pf = false, log_events = false;
    Counts count;
    std::vector<PrefetchFeedback> feedback;

    void trace(const char *event, uint64_t cycle, const Request &incoming,
               const Request &owner, uint64_t service_cycle = 0) const;
    size_t set_begin(uint64_t block) const;
    void set_rank(size_t begin, size_t way, size_t rank);
    void tag_lookup(uint64_t cycle, Request req, Ready ready, Lookup lookup);
    void fill(uint64_t cycle, uint64_t block);
    void observe(Owner &owner, const Request &req, uint64_t cycle, bool resident);
    void record_feedback(const Owner &owner, bool useful, uint64_t cycle, CacheAccess touch);
};
