// Synthetic event sequences against the simulator's production interfaces.
#include <array>
#include <cassert>
#include <iostream>
#include <optional>

#include "spdlog/spdlog.h"
#include "spdlog/fmt/ostr.h"
#include "resource_schedule.h"
#include "stride_prefetcher.h"
#include "bfetch.h"
#include "cache.h"
#include "parameters.h"

#ifdef NDEBUG
#error "Compile this test with assertions enabled"
#endif

namespace {
constexpr uint64_t A = 0x1000, B = 0x2000, C = 0x3000;
constexpr uint64_t first_block = 0x10000;

struct Fixture {
    BFetch bf;
    uint64_t cycle = 0, last_tick = 0;
    std::optional<std::array<uint64_t, 3>> pending_write;

    void advance(uint64_t to) {
        while (last_tick < to) {
            ++last_tick;
            if (pending_write && (*pending_write)[2] == last_tick) {
                bf.record_write(1, (*pending_write)[0], (*pending_write)[1], last_tick);
                pending_write.reset();
            }
            bf.tick(last_tick);
        }
    }

    explicit Fixture(uint64_t period, bool filter = true, int mht_entries = BFetch::MHT_ENTRIES,
                     int initial = 2) {
        BFetch::Config config;
        config.filter_init = initial;
        config.max_depth = 1;
        config.probe_period = period;
        config.per_load_filter = filter;
        config.mht_entries = mht_entries;
        bf.configure(config, nullptr);
    }

    // Every basic block has one branch and one load using r1. Train offset
    // zero at commit. Later decodes can select an exact block via a ready r1.
    void decode(uint64_t pc, uint64_t value, uint64_t ready_after = 0) {
        cycle += 4;
        advance(cycle);
        if (ready_after) pending_write = std::array<uint64_t, 3>{cycle, value, cycle + ready_after};
        else bf.record_write(1, cycle, value, cycle);
        BranchRecord branch;
        branch.pc = pc ^ 4;
        branch.next_pc = pc;
        branch.taken = true;
        bf.on_branch_decode({branch}, cycle);
        ExecuteInfo committed;
        committed.dec_info.insn_class = InstClass::uncondDirectBranchInstClass;
        committed.next_pc = pc;
        bf.on_commit(branch.pc, committed);
    }

    void train(uint64_t pc) {
        decode(pc, first_block);
        advance(cycle + 2);  // complete the first walk before the load retires
        ExecuteInfo load;
        load.dec_info.insn_class = InstClass::loadInstClass;
        load.dec_info.src_reg_info = {1};
        load.mem_va = first_block;
        bf.on_commit(pc, load);
    }

    // This helper expects an initially empty queue.
    std::optional<Prefetch> candidate(uint64_t pc, uint64_t block) {
        decode(pc, block);
        Prefetch p;
        advance(cycle + 1);
        assert(!bf.issue(p, cycle + 1));  // lookup + calculate have not both elapsed
        advance(cycle + 2);
        if (!bf.issue(p, cycle + 2)) return std::nullopt;
        assert(p.address == block && p.pc == pc && p.cycle_generated == cycle + 2);
        return p;
    }

    Prefetch expect(uint64_t pc, uint64_t block, bool probe) {
        auto p = candidate(pc, block);
        assert(p && p->probe == probe);
        return *p;
    }

    void suppress(uint64_t pc) {
        bf.filter_feedback(pc, false);
        bf.filter_feedback(pc, false);
    }
};

void submit(cache_t &l1, const Prefetch &p) {
    l1.request(p.cycle_generated, p.address, CacheAccess::BFetch, p.pc, p.probe);
    l1.advance(p.cycle_generated + 2); // one tag cycle and one memory cycle in this fixture
}

void demand(cache_t &l1, uint64_t cycle, uint64_t address) {
    l1.request(cycle, address, CacheAccess::Load);
    l1.advance(cycle + 2);
}

// Resolve exactly one event with the identity that the L1 actually retained.
void feedback(cache_t &l1, BFetch &bf, const Prefetch &p, bool useful) {
    auto events = l1.take_pf_feedback();
    assert(events.size() == 1);
    const auto &event = events.front();
    assert(event.pc == p.pc && event.probe == p.probe && event.useful == useful);
    bf.filter_feedback(event.pc, event.useful, event.probe);
}

void lifecycle() {
    Fixture f(1);
    cache_t l1(64, 1, 64, 1, nullptr);
    l1.enable_pf_tracking();
    f.train(A);
    // Two actual L1 evictions lower all three counters from 2 to 1 to 0.
    for (unsigned i = 0; i < 2; ++i) {
        auto ordinary = f.expect(A, first_block + i * 64, false);
        submit(l1, ordinary);
        demand(l1, f.cycle + 4, 0x80000);
        feedback(l1, f.bf, ordinary, false);
    }
    auto unused = f.expect(A, 0x20000, true);
    submit(l1, unused);
    demand(l1, f.cycle + 4, 0x80000);
    feedback(l1, f.bf, unused, false);  // saturates at zero
    auto useful = f.expect(A, 0x30000, true);
    submit(l1, useful);
    demand(l1, f.cycle + 4, useful.address);
    // Event buffered but not delivered. An intervening candidate still probes.
    auto pending = f.expect(A, 0x40000, true);
    feedback(l1, f.bf, useful, true);
    auto ordinary = f.expect(A, 0x50000, false);
    submit(l1, pending);
    submit(l1, ordinary);               // evicts the older unused probe
    feedback(l1, f.bf, pending, false); // re-suppresses this PC
    auto again = f.expect(A, 0x60000, true);
    submit(l1, again);
    feedback(l1, f.bf, ordinary, false); // evicted at saturated zero
    demand(l1, f.cycle + 4, again.address);
    feedback(l1, f.bf, again, true);
    demand(l1, f.cycle + 6, again.address);
    assert(l1.take_pf_feedback().empty());  // one outcome per fill
    f.expect(A, 0x70000, false);
    std::puts("CASE lifecycle");
    f.bf.print_stats();
}

void cadence() {
    Fixture f(64);
    f.train(A); f.train(B); f.train(C);
    f.suppress(A); f.suppress(B);
    for (unsigned i = 1; i <= 128; ++i) {
        const auto block = first_block + i * 64;
        // Ordinary accesses and elapsed cycles between candidates do not tick the phase.
        f.expect(C, block + 0x10000, false);
        auto p = f.candidate(i % 3 == 0 ? A : B, block);
        assert(p.has_value() == (i % 64 == 0));
        if (p) assert(p->probe);
    }
    Fixture off(0);
    off.train(A);
    auto inflight = off.expect(A, 0x90000, false);
    cache_t l1(64, 1, 64, 1, nullptr);
    l1.enable_pf_tracking();
    submit(l1, inflight);
    off.suppress(A);
    for (unsigned i = 0; i < 128; ++i) assert(!off.candidate(A, first_block + i * 64));
    demand(l1, off.cycle + 3, inflight.address);
    feedback(l1, off.bf, inflight, true); // delayed ordinary feedback while suppressed
    off.expect(A, 0xb0000, false);
    std::puts("CASE disabled");
    off.bf.print_stats();
    Fixture bypass(1, false);
    bypass.train(A); bypass.suppress(A);
    bypass.expect(A, first_block, false);

    Fixture periodic(3);  // non-power-of-two interval
    periodic.train(A);
    periodic.expect(A, first_block, false);
    periodic.suppress(A);
    for (unsigned i = 1; i <= 5; ++i) {
        // Third opportunity is eligible, but matches the recent-block filter.
        assert(!periodic.candidate(A, i == 3 ? first_block : first_block + i * 64));
    }
    periodic.expect(A, 0x30000, true);
    std::puts("CASE duplicate");
    periodic.bf.print_stats();
}

void replacement_and_alias() {
    Fixture f(1, true, 1);  // all blocks conflict in the one-entry MHT
    f.train(A); f.suppress(A);
    auto p = f.expect(A, first_block, true);
    cache_t l1(64, 1, 64, 1, nullptr);
    l1.enable_pf_tracking();
    submit(l1, p);
    f.train(B); f.suppress(B);
    assert(!f.candidate(A, first_block + 64));  // A's address history was replaced
    auto other = f.expect(B, first_block + 128, true);
    // Model a redundant prefetch reaching a still-resident/outstanding line.
    // Its origin must not steal ownership. No filter feedback on the hit.
    l1.request(f.cycle + 2, p.address, CacheAccess::BFetch, other.pc, other.probe);
    l1.advance(f.cycle + 3);
    assert(l1.take_pf_feedback().empty());
    demand(l1, f.cycle + 3, p.address);
    feedback(l1, f.bf, p, true);
    f.expect(B, 0x30000, true);
    f.train(A); f.expect(A, 0x40000, false);
    std::puts("CASE replaced");
    l1.stats();

    Fixture alias(1);
    // filter_index(A, t) = (1775,1621,716), alias_pc = (357,453,716).
    constexpr uint64_t alias_pc = 0x1d9c;
    alias.train(A); alias.train(alias_pc);
    alias.suppress(A);                         // alias_pc now sums 2+2+0
    alias.expect(alias_pc, first_block, false);
    alias.bf.filter_feedback(alias_pc, false);  // both PCs suppressed
    alias.expect(alias_pc, first_block + 64, true);
    auto owner = alias.expect(A, first_block + 128, true);
    alias.bf.filter_feedback(owner.pc, true, owner.probe);
    alias.expect(A, 0x30000, false);
    alias.expect(alias_pc, 0x40000, false);    // shared bucket crosses alias threshold
}

void saturated_feedback() {
    Fixture f(1);
    f.train(A); f.suppress(A);
    auto pending = f.expect(A, first_block, true);
    // While this probe is outstanding, other feedback saturates the three buckets at 7.
    for (int i = 0; i < 9; ++i) f.bf.filter_feedback(A, true);
    f.bf.filter_feedback(pending.pc, true, pending.probe);
    for (int i = 0; i < 6; ++i) f.bf.filter_feedback(A, false);
    f.expect(A, first_block + 64, false); // sum 3 at the inclusive threshold
    f.bf.filter_feedback(A, false);
    f.expect(A, first_block + 128, true); // sum zero
    std::puts("CASE saturated");
    f.bf.print_stats();
}

void unknown_owner() {
    Fixture f(1, true, BFetch::MHT_ENTRIES, 0);  // Source kind distinguishes architectural PC zero from stride
    f.train(0);
    auto zero = f.expect(0, first_block, true);
    cache_t l1(64, 1, 64, 1, nullptr);
    l1.enable_pf_tracking();
    submit(l1, zero);
    demand(l1, f.cycle + 4, zero.address);
    feedback(l1, f.bf, zero, true);
    f.expect(0, first_block + 64, false);  // attributed to the real zero-PC load
    std::puts("CASE zero_pc");
    f.bf.print_stats();
}

void spatial_and_ready() {
    Fixture f(2);
    f.train(A);
    ExecuteInfo neighbor;
    neighbor.dec_info.insn_class = InstClass::loadInstClass;
    neighbor.dec_info.src_reg_info = {1};
    neighbor.mem_va = first_block + 64;
    f.bf.on_commit(A + 8, neighbor);  // same base register, spatial +1 bit
    f.suppress(A);
    f.decode(A, 0x70000, 2); // youngest write is too late for lookup at +1
    Prefetch p;
    f.advance(f.cycle + 1);
    assert(!f.bf.issue(p, f.cycle + 1));
    f.advance(f.cycle + 2);
    assert(f.bf.issue(p, f.cycle + 2));
    // Primary and spatial candidate share a generation cycle. Spatial is the second.
    assert(p.address == first_block + 64 && p.pc == A && p.probe);
    assert(!f.bf.issue(p, f.cycle + 2));
}

void pressure() {
    Fixture f(1);
    f.train(A); f.suppress(A);
    for (unsigned i = 0; i < BFetch::PF_QUEUE_ENTRIES; ++i) {
        f.decode(A, first_block + i * 64);
    }
    f.decode(A, first_block); // out of the 64-entry recent ring, still in queue
    f.decode(A, 0x70000);    // queue full
    f.advance(f.cycle + 2);
    Prefetch p;
    for (unsigned i = 0; i < BFetch::PF_QUEUE_ENTRIES; ++i) {
        assert(f.bf.issue(p, f.cycle + 2));
        assert(p.probe && p.address == first_block + i * 64);
    }
    assert(!f.bf.issue(p, f.cycle + 2));

    auto delayed = f.expect(A, 0x80000, true);
    resource_schedule lane(1);
    assert(lane.schedule(delayed.cycle_generated, 0) == delayed.cycle_generated);
    assert(lane.schedule(delayed.cycle_generated, 0) == MAX_CYCLE);
    f.bf.put_back(delayed);
    const auto last = f.bf.last_issue_cycle(delayed);
    for (auto cycle = delayed.cycle_generated + 1; cycle <= last; ++cycle) {
        assert(lane.schedule(cycle, 0) == cycle);
        assert(lane.schedule(cycle, 0) == MAX_CYCLE);
    }
    assert(f.bf.issue(p, last + 1));
    assert(p.probe && p.cycle_generated == delayed.cycle_generated && p.address == delayed.address);
    assert(f.bf.last_issue_cycle(p) == p.cycle_generated + BFetch::PF_AGE_LIMIT);
    f.bf.drop(p);  // drain invokes this when the allowed window was exhausted

    std::puts("CASE pressure");
    f.bf.print_stats();

    // The real last-level memory scheduler delays a second same-cycle block.
    // Compare ordinary and probe requests with identical cycles and addresses.
    for (bool probe : {false, true}) {
        mem_bandwidth_t bandwidth(10);
        cache_t ll(128, 1, 64, 1, nullptr);
        ll.set_mem_bandwidth(&bandwidth);
        cache_t upper(128, 1, 64, 1, &ll);
        uint64_t first = 0, second = 0;
        upper.request(8, first_block, CacheAccess::BFetch, A, probe, [&](uint64_t t) { first = t; });
        upper.request(8, first_block + 64, CacheAccess::BFetch, A, probe, [&](uint64_t t) { second = t; });
        upper.advance(100);
        assert(second == first + 10 && bandwidth.requests == 2 && bandwidth.queued_cycles == 10);
        std::puts(probe ? "CASE memory_probe" : "CASE memory_ordinary");
        ll.stats();
    }
}

}  // namespace

int main() {
    MAIN_MEMORY_LATENCY = 1; // directed one-level fixture, exercised at the fill boundary
    lifecycle();
    cadence();
    replacement_and_alias();
    saturated_feedback();
    unknown_owner();
    spatial_and_ready();
    pressure();
    std::cout << "PASS retry lifecycle, cadence, replacement and aliasing, queue and bandwidth\n";
}
