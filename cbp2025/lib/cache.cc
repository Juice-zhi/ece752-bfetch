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

#include "cache.h"
#include "parameters.h"

#include <algorithm>
#include <cassert>
#include <cstdio>
#include <cstdlib>
#include <queue>
#include <stdexcept>
#include <tuple>

namespace {
uint64_t after(uint64_t cycle, uint64_t delay) {
    if (delay >= UINT64_MAX - cycle)
        throw std::overflow_error("cache event exceeds modeled cycle range");
    return cycle + delay;
}

bool is_prefetch(CacheAccess kind) {
    return kind == CacheAccess::Stride || kind == CacheAccess::BFetch;
}

bool power_of_two(uint64_t n) { return n && (n & (n - 1)) == 0; }
}

mem_bandwidth_t::mem_bandwidth_t(uint64_t cycles_per_block) : period(cycles_per_block) {
    if (!period) throw std::invalid_argument("zero memory bandwidth period");
}

uint64_t mem_bandwidth_t::reserve(uint64_t cycle) {
    const auto slot = std::max(cycle / period, next_slot);
    if (slot == UINT64_MAX || slot > UINT64_MAX / period)
        throw std::overflow_error("memory transfer exceeds modeled cycle range");
    const auto start = std::max(cycle, slot * period);
    next_slot = slot + 1;
    ++requests;
    queued_cycles += start - cycle;
    return start;
}

struct cache_t::Timeline {
    using Key = std::tuple<uint64_t, unsigned, unsigned, uint64_t>;
    struct Event {
        Key key;
        std::function<void()> action;
        bool operator<(const Event &other) const { return key > other.key; }
    };
    std::priority_queue<Event> work;
    uint64_t now = 0, seq = 0;

    void add(uint64_t cycle, unsigned level, unsigned priority, std::function<void()> action) {
        if (cycle < now) throw std::logic_error("cache event submitted in the past");
        work.push({{cycle, level, priority, seq++}, std::move(action)});
    }
    void advance(uint64_t through) {
        if (through < now) throw std::logic_error("cache timeline reversed");
        while (!work.empty() && std::get<0>(work.top().key) <= through) {
            now = std::get<0>(work.top().key);
            // Remove before calling: a completion can add more work on this clock.
            auto action = work.top().action;
            work.pop();
            action();
        }
        now = through;
    }
};

cache_t::cache_t(uint64_t size, uint64_t ways, uint64_t bytes, uint64_t search, cache_t *next)
    : events(next ? next->events : std::make_shared<Timeline>()), next_level(next),
      level(next ? next->level + 1 : 1), blocksize(bytes), assoc(ways), latency(search) {
    if (!power_of_two(bytes) || !ways || size % bytes || size / bytes % ways ||
        !power_of_two(size / bytes / ways) || (next && next->blocksize < bytes))
        throw std::invalid_argument("invalid cache geometry");
    log_events = std::getenv("SIM_CACHE_LOG") != nullptr;
    set_count = size / bytes / ways;
    lines.resize(size / bytes);
    for (size_t i = 0; i < lines.size(); ++i) lines[i].rank = i % assoc;
}

void cache_t::trace(const char *event, uint64_t cycle, const Request &incoming,
                    const Request &owner, uint64_t service_cycle) const {
    if (!log_events) return;
    static const char *names[] = {"IF", "LOAD", "SQ", "STORE", "STRIDE", "BF"};
    fprintf(stderr, "C %s %lu %u %lu %s %lu %lu %lu %d %s %lu %lu %d %lu\n",
            event, cycle, level, blocksize, names[static_cast<unsigned>(incoming.kind)], incoming.cycle,
            incoming.address, incoming.pc, incoming.probe, names[static_cast<unsigned>(owner.kind)],
            owner.cycle, owner.pc, owner.probe, service_cycle);
}

size_t cache_t::set_begin(uint64_t block) const { return (block & (set_count - 1)) * assoc; }

void cache_t::set_rank(size_t begin, size_t way, size_t rank) {
    const size_t old = lines[way].rank;
    for (size_t i = begin; i < begin + assoc; ++i) {
        auto &r = lines[i].rank;
        if (r >= rank && r < old) ++r;
        else if (r > old && r <= rank) --r;
    }
    lines[way].rank = rank;
}

bool cache_t::is_resident(uint64_t address) const {
    const auto block = address / blocksize;
    const auto begin = set_begin(block);
    for (size_t i = begin; i < begin + assoc; ++i)
        if (lines[i].valid && lines[i].block == block) return true;
    return false;
}

void cache_t::request(uint64_t cycle, uint64_t address, CacheAccess kind, uint64_t pc,
                      bool probe, Ready ready, Lookup lookup) {
    if (cycle < events->now) throw std::logic_error("cache request submitted in the past");
    if (probe && kind != CacheAccess::BFetch) throw std::invalid_argument("probe requires B-Fetch source");
    const auto decision = after(cycle, latency);
    const unsigned priority = kind == CacheAccess::BFetch ? 2 : kind == CacheAccess::Stride ? 1 : 0;
    Request req{cycle, address, kind, pc, probe};
    trace("SUBMIT", cycle, req, req);
    ++count.pending_lookups;
    count.probe_pending_lookups += probe;
    events->add(decision, level, priority,
        [this, decision, req,
         ready = std::move(ready), lookup = std::move(lookup)]() mutable {
            tag_lookup(decision, req, std::move(ready), std::move(lookup));
        });
}

void cache_t::record_feedback(const Owner &owner, bool useful, uint64_t cycle, CacheAccess touch) {
    if (owner.first.kind == CacheAccess::BFetch)
        feedback.push_back({owner.first.pc, useful, owner.first.probe, cycle,
                            owner.first.cycle, owner.first.address, touch});
}

void cache_t::observe(Owner &owner, const Request &req, uint64_t cycle, bool resident) {
    if (!track_pf) return;
    if (is_prefetch(req.kind)) {
        ++count.pf_redundant;
        count.probe_redundant += req.probe;
        return;
    }
    if (!is_prefetch(owner.first.kind)) return;
    if (!owner.touched) {
        owner.touched = true;
        ++count.pf_useful;
        count.pf_late += !resident;
        const bool probe = owner.first.probe;
        if (req.kind == CacheAccess::Store) {
            ++count.first_store;
            count.probe_first_store += probe;
        } else if (req.kind == CacheAccess::ForwardedLoad) {
            ++count.first_forwarded;
            count.probe_first_forwarded += probe;
        } else if (req.kind == CacheAccess::Load) {
            ++count.first_load;
            count.probe_first_load += probe;
        }
        trace("TOUCH", cycle, req, owner.first);
        record_feedback(owner, true, cycle, req.kind);
    }
    if (req.kind == CacheAccess::Load && !owner.data_claimed) {
        owner.data_claimed = true;
        // A pending claimant is counted by fill() only when it receives its bytes.
        if (resident) {
            ++count.data_timely;
            count.probe_data_timely += owner.first.probe;
        }
    }
}

void cache_t::tag_lookup(uint64_t cycle, Request req, Ready ready, Lookup lookup) {
    --count.pending_lookups;
    count.probe_pending_lookups -= req.probe;
    const bool pf = is_prefetch(req.kind);
    count.accesses += !pf;
    count.pf_accesses += pf;
    const auto block = req.address / blocksize;
    const auto begin = set_begin(block);
    for (size_t way = begin; way < begin + assoc; ++way) {
        auto &line = lines[way];
        if (!line.valid || line.block != block) continue;
        trace("HIT", cycle, req, line.owner.first);
        observe(line.owner, req, cycle, true);
        set_rank(begin, way, 0);
        if (!pf) {
            ++count.demand_completed;
            count.demand_lat_sum += cycle - req.cycle;
        }
        if (lookup) lookup(true);
        if (ready) ready(cycle);
        return;
    }

    auto [it, first] = pending.try_emplace(block);
    auto &miss = it->second;
    if (first) {
        miss.owner.first = req;
        trace("ALLOC", cycle, req, req);
        count.misses += !pf;
        count.pf_misses += pf;
    } else {
        count.merges += !pf;
        count.pf_merges += pf;
        trace("MERGE", cycle, req, miss.owner.first);
        miss.merged_demand |= !pf;
        observe(miss.owner, req, cycle, false);
    }

    if (!pf) {
        miss.waiters.push_back([this, sent = req.cycle, ready = std::move(ready)](uint64_t done) {
            ++count.demand_completed;
            count.demand_lat_sum += done - sent;
            if (ready) ready(done);
        });
    } else if (ready) {
        miss.waiters.push_back(std::move(ready));
    }
    if (lookup) lookup(false);
    if (!first) return;

    // Only this level's allocating request descends; merging never steals its owner.
    auto returned = [this, block](uint64_t done) {
        events->add(done, 0, 0, [this, done, block] { fill(done, block); });
    };
    if (next_level) {
        next_level->request(cycle, req.address, req.kind, req.pc, req.probe, std::move(returned));
    } else {
        const auto start = mem_bw ? mem_bw->reserve(cycle) : cycle;
        trace("MEM", cycle, req, req, start);
        ++count.memory_requests;
        count.memory_read_bytes += blocksize;
        count.memory_wait_cycles += start - cycle;
        count.probe_mem_requests += req.probe;
        if (req.probe) count.probe_mem_wait += start - cycle;
        returned(after(start, MAIN_MEMORY_LATENCY));
    }
}

void cache_t::fill(uint64_t cycle, uint64_t block) {
    auto node = pending.extract(block);
    assert(!node.empty());
    auto &miss = node.mapped();
    const auto begin = set_begin(block);
    size_t victim = begin;
    for (size_t way = begin; way < begin + assoc; ++way) {
        if (!lines[way].valid) { victim = way; break; }
        if (lines[way].rank > lines[victim].rank) victim = way;
    }
    auto &line = lines[victim];
    if (line.valid) trace("EVICT", cycle, miss.owner.first, line.owner.first);
    trace("FILL", cycle, miss.owner.first, miss.owner.first);
    if (track_pf && line.valid && is_prefetch(line.owner.first.kind) && !line.owner.touched) {
        trace("UNUSED", cycle, miss.owner.first, line.owner.first);
        ++count.pf_useless;
        record_feedback(line.owner, false, cycle, miss.owner.first.kind);
    }
    line.valid = true;
    line.block = block;
    line.owner = miss.owner;
    const bool insert_lru = pf_fill_lru && is_prefetch(line.owner.first.kind) && !miss.merged_demand;
    set_rank(begin, victim, insert_lru ? assoc - 1 : 0);
    if (miss.owner.data_claimed) {
        ++count.data_late;
        count.probe_data_late += miss.owner.first.probe;
    }
    for (auto &waiter : miss.waiters) waiter(cycle);
}

void cache_t::advance(uint64_t through) { events->advance(through); }

uint64_t cache_t::next_event_cycle() const {
    return events->work.empty() ? UINT64_MAX : std::get<0>(events->work.top().key);
}

std::vector<PrefetchFeedback> cache_t::take_pf_feedback() {
    std::vector<PrefetchFeedback> result;
    result.swap(feedback);
    return result;
}

uint64_t cache_t::untouched_probes(bool resident) const {
    uint64_t n = 0;
    if (resident) {
        for (const auto &line : lines)
            n += line.valid && line.owner.first.probe && !line.owner.touched;
    } else {
        for (const auto &entry : pending)
            n += entry.second.owner.first.probe && !entry.second.owner.touched;
    }
    return n;
}

uint64_t cache_t::buffered_probe_feedback() const {
    return std::count_if(feedback.begin(), feedback.end(),
                         [](const PrefetchFeedback &f) { return f.probe; });
}

void cache_t::stats() const {
    const auto ratio = [](uint64_t n, uint64_t d) { return d ? double(n) / d : 0.0; };
    printf("\taccesses   = %lu\n", count.accesses);
    printf("\tmisses     = %lu\n", count.misses);
    printf("\tmiss ratio = %.2f%%\n", 100 * ratio(count.misses, count.accesses));
    printf("\tpf accesses   = %lu\n", count.pf_accesses);
    printf("\tpf misses     = %lu\n", count.pf_misses);
    printf("\tpf miss ratio = %.2f%%\n", 100 * ratio(count.pf_misses, count.pf_accesses));
    printf("\tavg demand latency = %.2f\n", ratio(count.demand_lat_sum, count.demand_completed));
    printf("\tdemand responses = %lu\n", count.demand_completed);
    printf("\tdemand pending merges = %lu\n\tpf pending merges = %lu\n", count.merges, count.pf_merges);
    printf("\tpending fills = %zu\n\tpending lookups = %lu\n", pending.size(), count.pending_lookups);
    if (track_pf) {
        printf("\tpf useful     = %lu\n", count.pf_useful);
        printf("\tpf late       = %lu\n", count.pf_late);
        printf("\tpf useless    = %lu\n", count.pf_useless);
        printf("\tpf redundant  = %lu\n", count.pf_redundant);
        printf("\tpf first touch load / forwarded / store = %lu / %lu / %lu\n",
               count.first_load, count.first_forwarded, count.first_store);
        printf("\tpf first cache-data response timely / late = %lu / %lu\n", count.data_timely, count.data_late);
        printf("Retry L1 redundant :%lu\n", count.probe_redundant);
        printf("Retry L1 first load touch :%lu\n", count.probe_first_load);
        printf("Retry L1 first forwarded touch :%lu\n", count.probe_first_forwarded);
        printf("Retry L1 first store touch :%lu\n", count.probe_first_store);
        printf("Retry L1 first timely data response :%lu\n", count.probe_data_timely);
        printf("Retry L1 first late data response :%lu\n", count.probe_data_late);
        printf("Retry L1 unresolved resident :%lu\n", untouched_probes(true));
        printf("Retry L1 unresolved pending :%lu\n", untouched_probes(false));
        printf("Retry L1 unresolved lookup :%lu\n", count.probe_pending_lookups);
        printf("Retry L1 undelivered feedback :%lu\n", buffered_probe_feedback());
        printf("\tundelivered B-Fetch feedback = %zu\n", feedback.size());
    }
    if (!next_level) {
        printf("Retry memory requests :%lu\n", count.probe_mem_requests);
        printf("Retry memory wait cycles :%lu\n", count.probe_mem_wait);
    }
}
