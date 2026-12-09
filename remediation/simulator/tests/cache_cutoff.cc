// A stopped clock is an observation boundary, including feedback awaiting delivery.
#include "cache.h"
#include "parameters.h"

#include <cassert>
#include <cstdio>

void report(cache_t &cache, const char *phase) {
    std::printf("AT %s\n", phase);
    cache.stats();
}

int main() {
    MAIN_MEMORY_LATENCY = 5;
    cache_t l1(64, 1, 64, 1, nullptr);
    l1.enable_pf_tracking();
    l1.request(0, 0, CacheAccess::BFetch, 0, true);
    report(l1, "submitted");
    l1.advance(1);
    report(l1, "allocated");
    l1.advance(6);
    report(l1, "filled");
    l1.request(6, 0, CacheAccess::Load);
    l1.advance(7);
    report(l1, "first-touch");
    l1.request(7, 64, CacheAccess::BFetch, 4);
    l1.request(13, 128, CacheAccess::BFetch, 8, true);
    l1.request(19, 128, CacheAccess::Store);
    l1.advance(20);
    report(l1, "mixed");
    auto events = l1.take_pf_feedback();
    assert(events.size() == 3);
    assert(events[0].pc == 0 && events[0].probe && events[0].useful && events[0].cycle == 7);
    assert(events[1].pc == 4 && !events[1].probe && !events[1].useful && events[1].cycle == 19);
    assert(events[2].pc == 8 && events[2].probe && events[2].useful && events[2].cycle == 20);
    report(l1, "delivered");
}
