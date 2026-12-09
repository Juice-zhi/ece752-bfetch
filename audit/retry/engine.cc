// Test-only access to explicit engine pre-states is enabled by -fno-access-control.
// No simulator source is patched. Build once for each pinned header set.
#include <algorithm>
#include <array>
#include <cassert>
#include <cstdint>
#include <deque>
#include <iostream>
#include <limits>
#include <string>
#include "spdlog/spdlog.h"
#include "spdlog/fmt/ostr.h"
#include "resource_schedule.h"
#include "stride_prefetcher.h"
#include "bfetch.h"

#ifdef NDEBUG
#error "This audit needs assertions"
#endif

constexpr uint64_t PC = 0x1000, PC2 = 0x2000;

BFetch engine(uint64_t period, int initial = 0) {
    BFetch::Config c;
    c.filter_init = initial;
    c.probe_period = period;
    BFetch b;
    b.configure(c, nullptr);
    return b;
}

void exhaustive_updates() {
    auto b = engine(64);
    std::array<size_t,3> ix;
    for (int i = 0; i < 3; ++i) ix[i] = b.filter_index(PC, i);
    uint64_t checked = 0;
    for (int x = 0; x < 8; ++x) for (int y = 0; y < 8; ++y) for (int z = 0; z < 8; ++z) {
        const std::array<int,3> start{x,y,z};
        for (int threshold = 0; threshold <= 21; ++threshold) {
            for (int useful = 0; useful <= 1; ++useful) {
                for (int marked = 0; marked <= 1; ++marked) {
                    b.filter_threshold = threshold;
                    for (int i = 0; i < 3; ++i) b.filter[i][ix[i]] = start[i];
                    assert(b.filter_allows(PC) == (x+y+z >= threshold));
#ifdef REVISED
                    const auto up = b.stat_probe_recovered, down = b.stat_probe_suppressed;
                    const auto inc = b.stat_probe_increased, dec = b.stat_probe_decreased;
                    b.filter_feedback(PC, useful, marked);
#else
                    b.filter_feedback(PC, useful);
#endif
                    int final_sum = 0;
                    for (int i = 0; i < 3; ++i) {
                        int expected = std::clamp(start[i] + (useful ? 1 : -1), 0, 7);
                        assert(b.filter[i][ix[i]] == expected);
                        final_sum += expected;
                    }
                    assert(b.filter_allows(PC) == (final_sum >= threshold));
#ifdef REVISED
                    assert(b.stat_probe_increased - inc == (marked && final_sum > x+y+z));
                    assert(b.stat_probe_decreased - dec == (marked && final_sum < x+y+z));
                    assert(b.stat_probe_recovered - up == (marked && x+y+z < threshold && final_sum >= threshold));
                    assert(b.stat_probe_suppressed - down == (marked && x+y+z >= threshold && final_sum < threshold));
#endif
                    ++checked;
                }
            }
        }
    }
    std::cout << "exhaustive nonzero-PC feedback cases=" << checked << "\n";
}

void check_cadence() {
    for (unsigned period : {0,1,2,3,7,16,64,127}) {
        auto b = engine(period);
        b.filter_feedback(0x3000, true);   // distinct allowed PC
        assert(b.filter_allows(0x3000) && !b.filter_allows(PC) && !b.filter_allows(PC2));
        unsigned issued_a = 0, issued_b = 0;
        for (unsigned i = 1; i <= 4096; ++i) {
            if (i % 3 == 0) { // intersperse an ordinary candidate with a different address
                auto ordinary = (uint64_t{1} << 30) + i*64;
                b.candidate(ordinary, 0x3000, i, nullptr);
                Prefetch q;
                assert(b.issue(q, i) && q.address == ordinary);
            }
            uint64_t owner = i % 2 ? PC : PC2;
            uint64_t addr = 0x10000 + i*64;
            bool expected = period != 0 && i % period == 0;
            b.candidate(addr, owner, i, nullptr);
            Prefetch out;
            assert(b.issue(out, i) == expected);
            if (expected) {
                assert(out.pc == owner && out.address == addr);
#ifdef REVISED
                assert(out.probe);
#endif
                (owner == PC ? issued_a : issued_b)++;
            }
        }
        std::cout << "period=" << period << " blocked_A=2048 blocked_B=2048 grants_A="
                  << issued_a << " grants_B=" << issued_b << "\n";
    }
}

void boundary() {
    const auto max = std::numeric_limits<uint64_t>::max();
    auto b = engine(3);
    // Before opportunity 2^64-1: (2^64-2) mod 3 = 2.
#ifdef REVISED
    b.probe_phase = 2;
#else
    b.probe_counter = max - 1;
#endif
    std::string sequence;
    for (unsigned i = 1; i <= 5; ++i) {
        b.candidate(i*64, PC, i, nullptr);
        Prefetch p;
        sequence += b.issue(p,i) ? '1' : '0';
    }
    std::cout << "period=3 near unsigned rollover eligibility=" << sequence << "\n";
#ifdef REVISED
    assert(sequence == "10010");
    b = engine(max);
    b.probe_phase = max - 2;
    sequence.clear();
    for (unsigned i = 1; i <= 4; ++i) {
        b.candidate(i*64, PC, i, nullptr);
        Prefetch p;
        sequence += b.issue(p,i) ? '1' : '0';
    }
    assert(sequence == "0100");
    std::cout << "maximum-interval terminal comparison eligibility=" << sequence << "\n";
#else
    assert(sequence == "11001");
#endif
}

void zero_block() {
    auto b = engine(1);
    Prefetch p;
    b.candidate(0, PC, 1, nullptr);
    assert(!b.issue(p,1) && b.stat_dup_recent == 1);
    for (unsigned i = 1; i <= BFetch::RECENT_PF_ENTRIES; ++i) {
        b.candidate(i*64, PC, i, nullptr);
        assert(b.issue(p,i));
    }
    b.candidate(0, PC, 65, nullptr);
    assert(b.issue(p,65) && p.address == 0);
    std::cout << "cold virtual block=0 spuriously recent; can enqueue after 64 insertions\n";
}

void lost_probe() {
    auto b = engine(1);
    Prefetch p;
    const uint64_t addr = 0x80000;
    b.candidate(addr, PC, 1, nullptr);
    assert(b.issue(p, 60) && b.last_issue_cycle(p) < 60);
    b.drop(p);   // the scheduler could not reserve any lane by generation+32
    for (unsigned i = 1; i <= 1024; ++i) {
        b.candidate(addr, PC, 60+i, nullptr);
        assert(!b.issue(p, 60+i));
    }
    assert(b.stat_probes == 1025 && b.stat_issued == 0 && b.stat_dup_recent == 1024);
    // Exactly 64 distinct admissions flush the unissued address.
    for (unsigned i = 1; i <= 64; ++i) {
        b.candidate(addr+i*64, PC, 1100+i, nullptr);
        assert(b.issue(p,1100+i));
    }
    b.candidate(addr, PC, 1200, nullptr);
    assert(b.issue(p,1200));
    std::cout << "expired selected request: next 1024/1024 eligible duplicates, zero L1 issues; "
                 "another grant reaches issue after 64 other admissions\n";
}

void full_alias() {
    auto b = engine(1);
    constexpr uint64_t a = 0x23094636aec, c = 0x1c3f8715c4c;
    constexpr std::array<size_t,3> expected{1325,686,1666};
    for (int i = 0; i < 3; ++i)
        assert(b.filter_index(a,i) == expected[i] && b.filter_index(c,i) == expected[i]);
    assert(!b.filter_allows(a) && !b.filter_allows(c));
    Prefetch p;
    b.candidate(0x8000, a, 1, nullptr);
    assert(b.issue(p,1));
#ifdef REVISED
    b.filter_feedback(p.pc,true,p.probe);
#else
    b.filter_feedback(p.pc,true);
#endif
    assert(b.filter_allows(a) && b.filter_allows(c));
    b.candidate(0x9000, c, 2, nullptr);
    assert(b.issue(p,2) && p.pc == c);
    // An ordinary filter pass to the original address is still an address duplicate.
    b.candidate(0x8000, a, 3, nullptr);
    assert(!b.issue(p,3) && b.stat_dup_recent == 1);
#ifdef REVISED
    assert(b.recovered_pcs.size() == 1 && b.recovered_pcs.count(a) && b.awaiting_allowed.empty());
#endif
    std::cout << "complete aligned-PC alias: (1325,686,1666); two PCs open, one direct owner; "
                 "later ordinary filter pass duplicates original address\n";
}

void truth_inputs() {
    for (int variant = 0; variant < 3; ++variant) {
        auto b = engine(1);
        b.mode = LookaheadPredictor::Tournament;
        b.depth_limit = 2;
        const uint64_t br1 = 0x4000, br2 = 0x6000;
        const auto key1 = b.bb_key(br1, br1+8), key2 = b.bb_key(br2, br2+8);
        b.btb_update(br1, br1+8);
        b.btb_update(br2, br2+8);
        b.brtc_update(key1, br2, false, false);
        b.bb_key_cur = key1;
        b.learn_load(PC, BFetch::ZERO_REG, 0x20000, 0);
        b.bb_key_cur = key2;
        b.learn_load(PC2, BFetch::ZERO_REG, 0x30000, 0);
        BranchRecord first, second;
        first.pc = br1;
        first.next_pc = br1 + 8;
        first.taken = true;
        first.loads = {{PC, variant == 1 ? 0x90000u : 0x20000u}};
        second.pc = variant == 1 ? br2 + 64 : br2;
        second.next_pc = br2 + 8;
        second.taken = true;
        second.loads = {{PC2, 0x30000u}};
        std::deque<BranchRecord> truth{first};
        if (variant != 2) truth.push_back(second);
        b.run_lookahead(truth, 500);
        Prefetch p;
        assert(b.issue(p, 502) && p.pc == PC && p.address == 0x20000 && p.cycle_generated == 502);
        assert(b.issue(p, 503) && p.pc == PC2 && p.address == 0x30000 && p.cycle_generated == 503);
        assert(!b.issue(p, 503));
        assert(b.stat_probes == 2 && b.stat_offpath_candidates == (variant == 0 ? 0 : 1));
        assert(b.stat_onpath_correct == (variant == 0 ? 2 : variant == 1 ? 0 : 1));
    }
    std::cout << "tournament: truth match/mismatch/truncation yielded identical 2 probe addresses and cycles; "
                 "truncated second branch counted off path\n";
}

void arf_depth() {
    auto b = engine(1);
    uint64_t value = 0;
    b.record_write(1, 1, 900, 1);
    for (unsigned i = 2; i <= 32; ++i) b.record_write(1, i, 900+i, 200+i);
    assert(b.read_arf(1, 100, value) && value == 900);
    b.record_write(1, 33, 933, 233);
    assert(!b.read_arf(1, 100, value));
    assert(b.read_arf(1, 240, value) && value == 933);
    std::cout << "ARF retained ready value with 31 younger delayed writes, lost it with 32\n";
}

void overflow() {
    auto b = engine(1);
    b.bb_key_cur = 1;
    // Two legal uint64_t EAs are enough to learn an int64_t delta of 2^62.
    // A third visit in one walk yields loop_cnt=2 at bfetch.h:707.
    b.learn_load(PC, BFetch::ZERO_REG, 0x1000, 0);
    b.learn_load(PC, BFetch::ZERO_REG, (uint64_t{1} << 62) + 0x1000, 0);
    b.generate(1, 2, 0, 2, nullptr);
}

int main(int argc, char **argv) {
    if (argc == 2 && std::string(argv[1]) == "overflow") {
        overflow();
        return 0;
    }
    exhaustive_updates();
    check_cadence();
    boundary();
    zero_block();
    lost_probe();
    full_alias();
    truth_inputs();
    arf_depth();
}
