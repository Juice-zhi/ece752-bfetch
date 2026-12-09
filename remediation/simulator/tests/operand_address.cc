// Compile with -fno-access-control to seed a learned MHT state and inspect
// ARF results without exposing diagnostic knobs in the architectural interface.
#include <array>
#include <cassert>
#include <cstdint>
#include <cstdlib>
#include <iostream>
#include <random>
#include <vector>
#include "spdlog/spdlog.h"
#include "spdlog/fmt/ostr.h"
#include "resource_schedule.h"
#include "stride_prefetcher.h"
#include "bfetch.h"
#include "operand_readiness.h"

struct Operand { bool valid; uint64_t log_reg; };
struct Sources { Operand A, B, C; };

void operand_cases()
{
    // Include invalid poison identities, r65 with a deliberately poisoned timestamp,
    // and dependencies on integer, floating point and condition-flag producers.
    std::array<uint64_t, 66> ready{};
    for (size_t i = 0; i < ready.size(); ++i) ready[i] = 20 + i;
    ready[65] = UINT64_MAX;
    const Operand variants[] = {{false, UINT64_MAX}, {true, 65}, {true, 0}, {true, 17},
                                {true, 33}, {true, 64}};
    size_t count = 0;
    for (auto a : variants)
        for (auto b : variants)
            for (auto c : variants)
                for (auto earliest : {uint64_t{0}, uint64_t{32}, uint64_t{100}}) {
                    uint64_t expected = earliest;
                    for (auto source : {a, b, c})
                        if (source.valid && source.log_reg < 65)
                            expected = std::max(expected, ready.at(source.log_reg));
                    uint64_t actual = earliest;
                    for_each_source(Sources{a,b,c}, [&](uint64_t reg) {
                        actual = std::max(actual, ready.at(reg));
                    });
                    assert(actual == expected);
                    ++count;
                }
    std::cout << count << " operand placement/timestamp cases\n";
}

void modular_addresses()
{
    std::mt19937_64 rng(752);
    for (unsigned i = 0; i < 130; ++i) {
        BFetch engine;
        const uint64_t previous = i == 0 ? 0x1000 : rng();
        const uint64_t delta = i == 0 ? uint64_t{1} << 62 : rng();
        const uint64_t training_base = rng(), read_base = rng();
        const uint64_t ea = previous + delta;
        const unsigned repeats = i == 0 ? 2 : i % 64;
        engine.bb_key_cur = 7;
        engine.learn_load(0x3000, 1, previous, training_base);
        engine.learn_load(0x3000, 1, ea, training_base);
        engine.record_write(1, 99, read_base, 1);
        engine.lookup({2, 7, static_cast<int>(repeats), {}, false});
        engine.tick(3);
        Prefetch request;
        assert(engine.issue(request, 3));
        // Independent wide arithmetic, project onto the 64-bit address bus and align.
        const __uint128_t full = __uint128_t{read_base} + ea - training_base +
                                 __uint128_t{repeats} * delta;
        assert(request.address == (static_cast<uint64_t>(full) & ~uint64_t{63}));
    }
    std::cout << "130 MHT learning to issued address cases, seed 752, full 64-bit domain\n";
}

void completed_values()
{
    BFetch engine;
    uint64_t value = UINT64_MAX;
    assert(!engine.read_arf(1, 9, value));
    engine.record_write(1, 1, 0x1000, 10);
    // The 32 younger operations in the original witness are pending in the core,
    // so the architectural writeback interface receives none of them before 500.
    assert(engine.read_arf(1, 101, value) && value == 0x1000);
    for (unsigned seq = 33; seq > 1; --seq)
        engine.record_write(1, seq, seq * 64, 500 + (33 - seq));
    assert(engine.read_arf(1, 532, value) && value == 33 * 64);
    engine.record_write(1, 34, 123, 533);
    assert(engine.read_arf(1, 533, value) && value == 123);
    assert(engine.read_arf(65, 533, value) && value == 0);
    assert(!engine.read_arf(64, 533, value));
    std::cout << "ARF pending boundary, reversed completion order, later writer and zero register\n";
}

int main()
{
    operand_cases();
    modular_addresses();
    completed_values();
}
