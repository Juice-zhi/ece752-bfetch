// Positive controls ported from audit/retry/engine.cc at 0449ce48.
// Compile with -fno-access-control to set exact filter and phase pre-states.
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
                    const auto up = b.stat_probe_recovered, down = b.stat_probe_suppressed;
                    const auto inc = b.stat_probe_increased, dec = b.stat_probe_decreased;
                    b.filter_feedback(PC, useful, marked);
                    int final_sum = 0;
                    for (int i = 0; i < 3; ++i) {
                        int expected = std::clamp(start[i] + (useful ? 1 : -1), 0, 7);
                        assert(b.filter[i][ix[i]] == expected);
                        final_sum += expected;
                    }
                    assert(b.filter_allows(PC) == (final_sum >= threshold));
                    assert(b.stat_probe_increased - inc == (marked && final_sum > x+y+z));
                    assert(b.stat_probe_decreased - dec == (marked && final_sum < x+y+z));
                    assert(b.stat_probe_recovered - up == (marked && x+y+z < threshold && final_sum >= threshold));
                    assert(b.stat_probe_suppressed - down == (marked && x+y+z >= threshold && final_sum < threshold));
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
                assert(out.probe);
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
    b.probe_phase = 2;
    std::string sequence;
    for (unsigned i = 1; i <= 5; ++i) {
        b.candidate(i*64, PC, i, nullptr);
        Prefetch p;
        sequence += b.issue(p,i) ? '1' : '0';
    }
    std::cout << "period=3 near unsigned rollover eligibility=" << sequence << "\n";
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
}

int main() {
    exhaustive_updates();
    check_cadence();
    boundary();
}
