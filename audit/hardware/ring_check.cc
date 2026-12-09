#include <algorithm>
#include <cassert>
#include <cstdint>
#include <iostream>
#include <map>
#include <random>
#include "resource_schedule.h"

// Independent absolute-cycle oracle. An erroneous observed grant isn't fed
// back into the oracle. This differential checks the cumulative trajectory.
int main() {
    constexpr uint64_t width = 3;
    resource_schedule lanes(width);
    std::map<uint64_t, unsigned> oracle;
    std::mt19937_64 rng(752);
    uint64_t base = 0, query_mismatches = 0, reserve_mismatches = 0, earliest = 0;
    for (unsigned op = 0; op < 80000; ++op) {
        if (op % 400 == 0) {
            base += 67;
            lanes.advance_base_cycle(base);
            oracle.erase(oracle.begin(), oracle.lower_bound(base));
        }
        // Force the first ring expansion well after the initial wraparound.
        const auto window = op < 2400 ? 150u : 1050u;
        const auto start = base + rng() % window;
        uint64_t expected = start;
        while (oracle[expected] == width) ++expected;
        if (op % 4 == 0) {
            if (lanes.try_schedule(start) != expected) ++query_mismatches;
        } else {
            const uint64_t delta = rng() % 4;
            if (expected > start + delta) expected = MAX_CYCLE;
            else ++oracle[expected];
            if (lanes.schedule(start, delta) != expected) ++reserve_mismatches;
        }
        if (!earliest && (query_mismatches || reserve_mismatches)) earliest = op;
    }
    std::cout << "seed 752 operations 80000, query mismatches " << query_mismatches
              << ", reserve mismatches " << reserve_mismatches
              << ", first mismatch operation " << earliest << '\n';
    return (reserve_mismatches != 0 || query_mismatches != 0);
}
