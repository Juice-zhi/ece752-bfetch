// Isolated cache contract and ordering experiments. Only public interfaces are used.
#include <cassert>
#include <cstdint>
#include <cstdio>
#include "parameters.h"
#include "cache.h"

int main() {
    // Static storage intentionally provides defined initial bytes for unrelated
    // uninitialized instrumentation counters in pristine upstream versions.
    MAIN_MEMORY_LATENCY = 37;
    static cache_t production(256, 2, 64, 3, nullptr);
    static cache_t time_order(256, 2, 64, 3, nullptr);
#ifdef CVP1
    // Earliest CVP has no prefetch flag or is_hit interface. Use two ordinary accesses.
    auto later = production.access(90,true,0x2000);
    auto earlier = production.access(11,true,0x2008);
    auto first = time_order.access(11,true,0x2008);
    auto last = time_order.access(90,true,0x2000);
    assert(later==130 && earlier==130 && first==51 && last==93);
    std::printf("two ordinary loads: host completions 130,130; chronological 51,93\n");
#else
    auto late_first = production.access(90, true, 0x2000, true);
    bool resident_at_11 = production.is_hit(11, 0x2000);
    auto earlier_second = production.access(11, true, 0x2008);
    auto earlier_first = time_order.access(11, true, 0x2008);
    auto late_second = time_order.access(90, true, 0x2000, true);
    std::printf("host-order prefetch@90=%lu demand@11=%lu is_hit@11=%d; chronological demand@11=%lu prefetch@90=%lu\n",
                late_first, earlier_second, resident_at_11, earlier_first, late_second);
    assert(late_first == 130 && earlier_second == 130 && !resident_at_11);
    assert(earlier_first == 51 && late_second == 93);
    static cache_t pending(256, 2, 64, 3, nullptr);
    auto start = pending.access(11, true, 0x2000);
    auto merge = pending.access(20, true, 0x2008);
    assert(start == 51 && merge == 51 && !pending.is_hit(47,0x2000) && pending.is_hit(48,0x2000));
    std::printf("in-time merge@20=%lu lookup completes before fill@50=0 at fill@51=1\n", merge);
#endif
#ifdef PROJECT
    static cache_t mru(128, 2, 64, 3, nullptr), lru(128, 2, 64, 3, nullptr);
    for (bool insertion : {false,true}) {
        cache_t &two_ways = insertion ? lru : mru;
        two_ways.enable_pf_tracking();
        two_ways.set_pf_fill_lru(insertion);
        two_ways.access(10,true,0x2000,true,0x100);
        two_ways.access(25,true,0x2080,true,0x200);
        const auto evictions = two_ways.take_pf_feedback().size();
        bool has_a = two_ways.is_hit(80,0x2000);
        bool has_b = two_ways.is_hit(80,0x2080);
        std::printf("LRU insertion %d: after two distinct cold requests, A=%d B=%d eviction events=%zu\n",
                    insertion,has_a,has_b,evictions);
#ifdef INVALID_FIRST
        assert(has_a && has_b && !evictions);
#else
        assert(has_a == !insertion && has_b && evictions == unsigned(insertion));
#endif
    }
    mem_bandwidth_t bus(20);
    auto a=bus.reserve(19), b=bus.reserve(20), c=bus.reserve(20);
    std::printf("bucket grants for arrivals 19,20,20: %lu %lu %lu; wait %lu\n",a,b,c,bus.queued_cycles);
    assert(a==19 && b==20 && c==40 && bus.queued_cycles==20);
#endif
}
