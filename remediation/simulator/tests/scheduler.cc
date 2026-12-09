#include <algorithm>
#include <cstdint>
#include <iostream>
#include <limits>
#include <random>
#include <set>
#include <stdexcept>
#include <string>
#include <vector>

#include "resource_schedule.h"

static void expect(const char *event, uint64_t actual, uint64_t expected) {
    if (actual != expected)
        throw std::runtime_error(std::string(event) + " got " + std::to_string(actual)
                               + ", expected " + std::to_string(expected));
}

static void growth() {
    // 256 -> 512 in the old ring. Both depths are powers of two.
    for (unsigned width : {1u, 8u}) {
        resource_schedule lanes(width);
        lanes.advance_base_cycle(256);
        for (unsigned i = 0; i < width; ++i)
            expect("fill cycle 256", lanes.schedule(256, 0), 256);
        expect("full before growth", lanes.schedule(256, 0), MAX_CYCLE);
        expect("far reservation", lanes.schedule(513, 0), 513);
        expect("full after growth", lanes.schedule(256, 0), MAX_CYCLE);
        expect("no phantom at 512", lanes.schedule(512, 0), 512);
    }
}

static void aliases() {
    // No claims exist when the old ring grows to 768. Only the index can alias.
    resource_schedule lanes(1);
    expect("first request grows storage", lanes.schedule(512, 0), 512);
    expect("free cycle 0", lanes.schedule(0, 0), 0);
    expect("distinct free cycle 256", lanes.schedule(256, 0), 256);
    expect("512 remains reserved", lanes.schedule(512, 0), MAX_CYCLE);
    lanes.advance_base_cycle(256);
    expect("live cycle at base", lanes.schedule(256, 0), MAX_CYCLE);
}

static void arbitration() {
    // These priorities are supplied by this driver; the scheduler sees only cycles.
    resource_schedule ldst(2);
    expect("demand", ldst.schedule(7), 7);
    expect("load helper looks ahead", ldst.try_schedule(7), 7);
    expect("repeated query", ldst.try_schedule(7), 7);
    expect("stride", ldst.schedule(7, 0), 7);
    expect("B-Fetch must put back", ldst.schedule(7, 0), MAX_CYCLE);
    expect("query through full cycle", ldst.try_schedule(7), 8);
    ldst.advance_base_cycle(7);
    expect("base is still live", ldst.schedule(7, 0), MAX_CYCLE);
    expect("second demand", ldst.schedule(7, 1), 8);
    expect("B-Fetch retries next cycle", ldst.schedule(8, 0), 8);
    expect("inclusive deadline exhausted", ldst.schedule(7, 1), MAX_CYCLE);
    expect("unbounded demand", ldst.schedule(7), 9);
    ldst.advance_base_cycle(9);
    expect("partial cycle survives retirement", ldst.schedule(9, 0), 9);
    expect("second reservation survives retirement", ldst.schedule(9, 0), MAX_CYCLE);
}

static void limits() {
    resource_schedule lanes(1);
    const auto last = MAX_CYCLE - 1;
    expect("very distant claim", lanes.schedule(last - 1), last - 1);
    expect("early cycle coexists", lanes.schedule(0, 0), 0);
    expect("finite delay does not wrap", lanes.schedule(last - 1, 10), last);
    expect("no issuable cycle remains", lanes.try_schedule(last - 1), MAX_CYCLE);
    expect("no wrapped reservation", lanes.schedule(last, 7), MAX_CYCLE);
    expect("sentinel is not a grant", lanes.schedule(MAX_CYCLE), MAX_CYCLE);
    lanes.advance_base_cycle(last);
    expect("strict retirement across huge gap", lanes.schedule(last, 0), MAX_CYCLE);

    bool stale_request = false, backwards = false, zero_width = false;
    try { lanes.try_schedule(0); } catch (const std::logic_error &) { stale_request = true; }
    try { lanes.advance_base_cycle(last - 1); } catch (const std::logic_error &) { backwards = true; }
    try { resource_schedule invalid(0); } catch (const std::invalid_argument &) { zero_width = true; }
    expect("expired query rejected", stale_request, true);
    expect("backwards base rejected", backwards, true);
    expect("zero-width instance rejected", zero_width, true);
}

// A separate calendar per physical lane: find the earliest gap in *each* lane,
// reduce across lanes and reserve in one winning calendar. There is no count
// by cycle and the DUT's result never influences this reference state.
class LaneCalendars {
    std::vector<std::set<uint64_t>> calendars;
public:
    explicit LaneCalendars(unsigned width) : calendars(width) {}
    uint64_t earliest(uint64_t start, uint64_t delay, bool reserve) {
        uint64_t best = MAX_CYCLE;
        size_t winner = 0;
        for (size_t lane = 0; lane < calendars.size(); ++lane) {
            uint64_t cycle = start;
            while (calendars[lane].count(cycle)) ++cycle;
            if (cycle < best) {
                best = cycle;
                winner = lane;
            }
        }
        if (best == MAX_CYCLE || best - start > delay) return MAX_CYCLE;
        if (reserve) calendars[winner].insert(best);
        return best;
    }
    void advance(uint64_t base) {
        for (auto &calendar : calendars)
            calendar.erase(calendar.begin(), calendar.lower_bound(base));
    }
};

static void differential() {
    constexpr unsigned n = 24000;
    for (unsigned seed : {752u, 2025u, 0x5eedu}) {
        for (unsigned width : {1u, 2u, 3u, 8u}) {
            resource_schedule lanes(width);
            LaneCalendars reference(width);
            std::mt19937_64 rng(seed);
            uint64_t base = 0;
            for (unsigned i = 0; i < n; ++i) {
                if (i % 53 == 0) {
                    base += i % 424 == 0 ? rng() % 4000 : rng() % 9;
                    lanes.advance_base_cycle(base);
                    reference.advance(base);
                }
                const uint64_t start = base + rng() % (i % 7 ? 9 : 2400);
                const bool query = rng() % 5 == 0;
                uint64_t delay = MAX_CYCLE;
                if (!query && i % 4) delay = rng() % 3;
                const auto wanted = reference.earliest(start, delay, !query);
                const auto result = query ? lanes.try_schedule(start) : lanes.schedule(start, delay);
                if (result != wanted)
                    std::cerr << "seed=" << seed << " width=" << width << " op=" << i
                              << " base=" << base << " start=" << start << " delay=" << delay << '\n';
                expect(query ? "calendar query" : "calendar issue", result, wanted);
            }
        }
    }
    std::cout << "three seeds x four widths x 24000 operations = 288000 comparisons\n";
}

int main(int argc, char **argv) {
    if (argc != 2) return 2;
    try {
        std::string name = argv[1];
        if (name == "growth") growth();
        else if (name == "aliases") aliases();
        else if (name == "arbitration") arbitration();
        else if (name == "limits") limits();
        else if (name == "differential") differential();
        else return 2;
        std::cout << name << " PASS\n";
    } catch (const std::exception &error) {
        std::cerr << argv[1] << " FAIL " << error.what() << '\n';
        return 1;
    }
}
