// Directed audit counterexamples and an independent tick-by-tick L1 reference.
#include "cache.h"
#include "parameters.h"

#include <algorithm>
#include <cassert>
#include <iostream>
#include <map>
#include <random>
#include <tuple>
#include <vector>

#ifdef NDEBUG
#error "Cache event witnesses require assertions"
#endif

namespace {
using K = CacheAccess;
constexpr uint64_t A = 0x4000, B = A + 64, C = B + 64, owner = 0x1000;

void order() {
    MAIN_MEMORY_LATENCY = 150;
    for (bool reversed : {false, true}) {
        cache_t l1(64, 1, 64, 1, nullptr);
        l1.enable_pf_tracking();
        uint64_t done = 0;
        auto load = [&] { l1.request(100, A, K::Load, 0, false, [&](auto t) { done = t; }); };
        auto probe = [&] { l1.request(5, A, K::BFetch, owner, true); };
        if (reversed) { load(); probe(); } else { probe(); load(); }
        l1.advance(5);
        assert(l1.counts().probe_pending_lookups == 1 && l1.pending_fills() == 0);
        l1.advance(100);
        assert(l1.untouched_probes(false) == 1 && !l1.is_resident(A));
        assert(l1.take_pf_feedback().empty());
        l1.advance(101);
        auto f = l1.take_pf_feedback();
        assert(f.size() == 1 && f[0].useful && f[0].probe && f[0].pc == owner);
        assert(f[0].cycle == 101 && f[0].issue_cycle == 5 && !done && !l1.is_resident(A));
        assert(l1.counts().data_late == 0);
        l1.advance(156);
        assert(done == 156 && l1.is_resident(A) && l1.counts().data_late == 1);
        std::cout << "issue=5 lookup=6 demand=100 touch=" << f[0].cycle
                  << " fill=response=" << done << " reverse-submit=" << reversed << "\n";
    }

    cache_t later(64, 1, 64, 1, nullptr);
    later.enable_pf_tracking();
    later.request(90, A, K::BFetch, owner, true);
    later.request(10, A, K::Load);
    later.advance(200);
    assert(later.counts().probe_redundant == 1 && later.take_pf_feedback().empty());
    bool rejected = false;
    try { later.request(199, C, K::Load); }
    catch (const std::logic_error &) { rejected = true; }
    assert(rejected);  // architectural history is immutable after advance
}

void replacement() {
    MAIN_MEMORY_LATENCY = 5;
    for (bool insert_lru : {false, true}) {
        cache_t l1(128, 2, 64, 1, nullptr);
        l1.enable_pf_tracking();
        l1.set_pf_fill_lru(insert_lru);
        l1.request(0, A, K::BFetch, owner, true);
        l1.request(1, B, K::BFetch, owner + 4);
        l1.request(2, C, K::Load);
        l1.advance(5);
        assert(!l1.is_resident(A) && l1.pending_fills() == 3 && l1.take_pf_feedback().empty());
        l1.advance(7);
        assert(l1.is_resident(A) && l1.is_resident(B) && !l1.is_resident(C));
        l1.advance(8);
        const auto f = l1.take_pf_feedback();
        assert(f.size() == 1 && !f[0].useful && f[0].cycle == 8);
        assert(f[0].pc == (insert_lru ? owner + 4 : owner));
        assert(l1.is_resident(A) == insert_lru && l1.is_resident(B) != insert_lru);
        assert(l1.is_resident(C));
    }
    // Resident redundant prefetch promotes the existing owner, keeping the other victim possible.
    for (bool promote : {false, true}) {
        cache_t l1(128, 2, 64, 1, nullptr);
        l1.enable_pf_tracking();
        l1.request(0, A, K::BFetch, owner, true);
        l1.request(1, B, K::Stride);
        if (promote) l1.request(8, A, K::BFetch, owner + 4);
        l1.request(9, C, K::Load);
        l1.request(16, A, K::Load);
        l1.advance(50);
        auto f = l1.take_pf_feedback();
        assert(f.size() == 1 && f[0].pc == owner && f[0].probe && f[0].useful == promote);
    }
}

void sources() {
    MAIN_MEMORY_LATENCY = 5;
    for (auto source : {K::ForwardedLoad, K::Store, K::Load}) {
        cache_t l1(64, 1, 64, 1, nullptr);
        l1.enable_pf_tracking();
        l1.request(0, A, K::BFetch, 0, true); // real PC zero
        l1.request(1, A, source);
        l1.request(6, A, K::Load);
        l1.request(8, A, K::Load);
        l1.advance(2);
        auto f = l1.take_pf_feedback();
        assert(f.size() == 1 && f[0].pc == 0 && f[0].useful && f[0].touch == source);
        assert(l1.counts().data_late == 0 && l1.counts().data_timely == 0);
        l1.advance(30);
        auto &c = l1.counts();
        assert(c.pf_useful == 1 && c.pf_late == 1 && l1.take_pf_feedback().empty());
        assert(c.probe_first_forwarded == (source == K::ForwardedLoad));
        assert(c.probe_first_load == (source == K::Load));
        assert(c.probe_first_store == (source == K::Store));
        assert(c.probe_data_late == (source == K::Load));
        assert(c.probe_data_timely == (source != K::Load));
    }
    // Arrival ties are demand > stride > BFetch, even if submitted in the opposite order.
    for (bool include_load : {false, true}) {
        cache_t l1(64, 1, 64, 1, nullptr);
        l1.enable_pf_tracking();
        l1.request(2, A, K::BFetch, owner, true);
        l1.request(2, A, K::Stride);
        if (include_load) l1.request(2, A, K::Load);
        l1.request(4, A, K::Load);
        l1.advance(30);
        assert(l1.counts().probe_redundant == 1 && l1.take_pf_feedback().empty());
        assert(l1.counts().pf_misses == !include_load);
        assert(l1.counts().pf_useful == !include_load);
    }
}

void simultaneous() {
    MAIN_MEMORY_LATENCY = 5;
    // Two fills in one direct-mapped set, same return cycle. Both transactions
    // return to their own waiters, and the second fill replaces the first.
    cache_t l1(64, 1, 64, 1, nullptr);
    l1.enable_pf_tracking();
    std::vector<std::pair<int, uint64_t>> completions;
    l1.request(0, A, K::BFetch, 7, true, [&](auto t) { completions.emplace_back(7, t); });
    l1.request(0, B, K::BFetch, 8, false, [&](auto t) { completions.emplace_back(8, t); });
    l1.request(5, B, K::Load);
    l1.advance(6);
    assert((completions == std::vector<std::pair<int, uint64_t>>{{7, 6}, {8, 6}}));
    assert(l1.is_resident(B) && !l1.is_resident(A));
    const auto f = l1.take_pf_feedback();
    assert(f.size() == 2 && f[0].pc == 7 && !f[0].useful && f[1].pc == 8 && f[1].useful);
    assert(f[0].cycle == 6 && f[1].cycle == 6 && l1.counts().data_timely == 1);

    // A deeper resident hit returns a fill at the *same* cycle as an L1 lookup.
    // The prequeued shallower lookup has an older enqueue serial.
    cache_t llc(64, 1, 64, 3, nullptr), upper(64, 1, 64, 1, &llc);
    upper.enable_pf_tracking();
    llc.request(0, A, K::Load);
    upper.request(23, A, K::Load);
    upper.request(20, A, K::BFetch, owner, true);
    upper.advance(24);
    assert(upper.counts().probe_data_timely == 1 && upper.counts().pf_late == 0);
    assert(upper.is_resident(A));
}

void hierarchy() {
    MAIN_MEMORY_LATENCY = 10;
    mem_bandwidth_t bus(20);
    assert(bus.reserve(19) == 19 && bus.reserve(20) == 20 && bus.reserve(20) == 40);
    mem_bandwidth_t shared_bus(3);
    cache_t llc(128, 1, 128, 1, nullptr);
    llc.set_mem_bandwidth(&shared_bus);
    cache_t ic(128, 2, 64, 0, &llc), l1(128, 2, 64, 4, &llc);
    l1.enable_pf_tracking();
    uint64_t data_done = 0, inst_done = 0;
    l1.request(0, B, K::BFetch, owner, true, [&](auto t) { data_done = t; });
    // Host submission of data request comes first; fetch reaches the LLC earlier.
    ic.request(2, A, K::Fetch, 0, false, [&](auto t) { inst_done = t; });
    l1.request(12, B, K::Load); // tag search finishes after B's fill
    llc.advance(2);
    assert(!shared_bus.requests && !llc.pending_fills() && !data_done);
    ic.advance(3);
    assert(shared_bus.requests == 1 && !llc.counts().probe_mem_requests);
    llc.advance(13);
    assert(data_done == 13 && inst_done == 13 && llc.counts().pf_merges == 1);
    l1.advance(16);
    auto f = l1.take_pf_feedback();
    assert(f.size() == 1 && f[0].useful && f[0].probe && f[0].cycle == 16);
    assert(l1.counts().probe_data_timely == 1 && !l1.counts().pf_late);
    std::cout << "shared LLC: I lookup=2 LLC=3 D lookup=4 LLC=5 both fills=13 demand tag=16\n";

    MAIN_MEMORY_LATENCY = 0;
    cache_t zero(64, 1, 64, 0, nullptr);
    zero.enable_pf_tracking();
    zero.request(9, A, K::BFetch, owner, true);
    zero.request(9, A, K::Load);
    zero.advance(9);
    assert(zero.is_resident(A) && zero.counts().probe_redundant == 1);
    assert(zero.take_pf_feedback().empty() && zero.next_event_cycle() == UINT64_MAX);
}

struct Input {
    int time, block, id;
    K kind;
    bool probe;
};
bool pf(K kind) { return kind == K::Stride || kind == K::BFetch; }
int priority(K kind) { return kind == K::BFetch ? 2 : kind == K::Stride ? 1 : 0; }
using Output = std::tuple<uint64_t, bool, bool, uint64_t>; // cycle, useful, probe, PC
struct RefLine {
    Input original;
    bool touched = false;
    bool merged_demand = false;
    std::vector<int> waiting;
};
void differential(unsigned seed, bool lru) {
    // Independent one-set machine: integer ticks, explicit ordered list, immutable
    // lookup schedule, and separate per-cycle transfer completions. No production queue/ranks.
    MAIN_MEMORY_LATENCY = 7;
    std::mt19937 rand(seed);
    std::vector<Input> ops;
    constexpr int nr = 512, ways = 3;
    const K kinds[] = {K::Load, K::ForwardedLoad, K::Store, K::BFetch, K::Stride, K::BFetch};
    for (int i = 0; i < nr; ++i) {
        const auto k = kinds[rand() % 6];
        ops.push_back({int(rand() % 127), int(rand() % 9), i, k, k == K::BFetch && bool(rand() % 2)});
    }
    cache_t model(ways * 64, ways, 64, 2, nullptr);
    model.enable_pf_tracking();
    model.set_pf_fill_lru(lru);
    std::vector<int> actual(nr, -1), expected(nr, -1);
    for (auto op : ops)
        model.request(op.time, op.block * 64, op.kind, op.id, op.probe,
                      [&, id = op.id](auto t) { actual[id] = int(t); });
    std::stable_sort(ops.begin(), ops.end(), [](auto a, auto b) {
        return std::make_pair(a.time, priority(a.kind)) < std::make_pair(b.time, priority(b.kind));
    });
    std::vector<RefLine> resident;
    std::map<int, RefLine> inflight;
    std::map<int, std::vector<int>> due;
    int ptr = 0;
    for (int t = 0; t < 139; ++t) {
        std::vector<Output> events;
        for (auto block : due[t]) {
            auto line = inflight.at(block);
            inflight.erase(block);
            for (int id : line.waiting) expected[id] = t;
            if (resident.size() == ways) {
                const auto &dead = resident.back();
                if (!dead.touched && dead.original.kind == K::BFetch)
                    events.emplace_back(t, false, dead.original.probe, dead.original.id);
                resident.pop_back();
            }
            if (lru && pf(line.original.kind) && !line.merged_demand) resident.push_back(line);
            else resident.insert(resident.begin(), line);
        }
        while (ptr < nr && ops[ptr].time + 2 == t) {
            auto op = ops[ptr++];
            auto r = std::find_if(resident.begin(), resident.end(), [&](const RefLine &line) {
                return op.block == line.original.block;
            });
            if (r == resident.end() && !inflight.count(op.block)) {
                inflight.emplace(op.block, RefLine{op, false, false, {op.id}});
                due[t + 7].push_back(op.block);
                continue;
            }
            auto &line = r == resident.end() ? inflight.at(op.block) : *r;
            if (!pf(op.kind) && !line.touched && pf(line.original.kind)) {
                line.touched = true;
                if (line.original.kind == K::BFetch)
                    events.emplace_back(t, true, line.original.probe, line.original.id);
            }
            if (r == resident.end()) {
                line.waiting.push_back(op.id);
                line.merged_demand |= !pf(op.kind);
            } else {
                expected[op.id] = t;
                auto moved = *r;
                resident.erase(r);
                resident.insert(resident.begin(), moved);
            }
        }
        model.advance(t);
        std::vector<Output> observed;
        for (auto &f : model.take_pf_feedback()) observed.emplace_back(f.cycle, f.useful, f.probe, f.pc);
        assert(events == observed && actual == expected && model.pending_fills() == inflight.size());
        for (int b = 0; b < 9; ++b) {
            bool valid = std::any_of(resident.begin(), resident.end(),
                                     [b](const RefLine &line) { return line.original.block == b; });
            assert(model.is_resident(b * 64) == valid);
        }
    }
    assert(ptr == nr && model.next_event_cycle() == UINT64_MAX);
}
}

int main(int argc, char **argv) {
    if (argc == 2 && std::string(argv[1]) == "--timelines") {
        order(); hierarchy(); simultaneous();
        return 0;
    }
    order(); replacement(); sources(); hierarchy(); simultaneous();
    for (unsigned seed = 0; seed < 64; ++seed) {
        differential(seed, false);
        differential(seed, true);
    }
    std::cout << "PASS 64 seeds x 2 insertion policies x 512 requests; "
              << "timestamp, owner, source, latency and replacement witnesses\n";
}
