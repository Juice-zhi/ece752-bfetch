// Component tests for simulator ownership and timestamp semantics at 2e66acc.
// Build with assertions enabled. Uses production cache_t without a patch.
#include <cassert>
#include <cstdint>
#include <cstdio>

#include "cache.h"

#ifdef NDEBUG
#error "Enable assertions"
#endif

constexpr uint64_t block = 0x4000;
constexpr uint64_t owner = 0x1000;

void check_feedback(cache_t& l1, uint64_t pc, bool useful, bool probe) {
    auto events = l1.take_pf_feedback();
    assert(events.size() == 1 && events[0].pc == pc);
    assert(events[0].useful == useful && events[0].probe == probe);
}

void mixed_owners() {
    // Match the stride adapter's unknown (zero) PC and non-probe default.
    cache_t l1(64, 1, 64, 1, nullptr);
    l1.enable_pf_tracking();
    auto from_stride = l1.access(10, true, block, true);
    auto from_probe = l1.access(11, true, block, true, owner, true);
    assert(from_stride == from_probe && !l1.is_hit(11, block));
    l1.access(12, true, block);
    assert(l1.take_pf_feedback().empty());
    // Invert ownership; a stride hit and then a normal B-Fetch hit leave the probe owner.
    l1.access(20, true, block + 64, true, owner, true);
    l1.access(21, true, block + 64, true);
    l1.access(22, true, block + 64, true, owner + 4);
    assert(l1.take_pf_feedback().empty());
    l1.access(23, true, block + 64);
    check_feedback(l1, owner, true, true);
    l1.access(24, true, block + 64);
    assert(l1.take_pf_feedback().empty());
    puts("PASS first request owns shared tag in both source orders, late use once");
}

void lru_invalid() {
    // Compile with AUDIT_INVALID_FIRST only when testing the isolated diagnostic patch.
#ifdef AUDIT_INVALID_FIRST
    constexpr bool prefer_invalid = true;
#else
    constexpr bool prefer_invalid = false;
#endif
    // One two-way set. Only a single way has been filled.
    for (bool lru : {false, true}) {
        cache_t l1(128, 2, 64, 1, nullptr);
        l1.enable_pf_tracking();
        l1.set_pf_fill_lru(lru);
        l1.access(0, true, block, true, owner, true);
        l1.access(1, true, block + 64, true, owner + 4);
        const bool loses_first = lru && !prefer_invalid;
        if (loses_first) check_feedback(l1, owner, false, true);
        else assert(l1.take_pf_feedback().empty());
        assert(l1.is_hit(1000, block) == !loses_first);
        assert(l1.is_hit(1000, block + 64));
    }
    puts(prefer_invalid ? "PASS diagnostic invalid-first LRU and MRU both retain the cold lines"
                        : "PASS LRU insertion evicts only valid probe despite an empty way; MRU control retains both");
}

void host_order() {
    for (bool chronological : {false, true}) {
        cache_t l1(64, 1, 64, 1, nullptr);
        l1.enable_pf_tracking();
        if (chronological) {
            l1.access(5, true, block, true, owner, true);
            auto completion = l1.access(100, true, block);
            check_feedback(l1, owner, true, true);
            printf("cycle-order issue@5 demand@100: demand done %lu, useful probe\n", completion);
        } else {
            auto completion = l1.access(100, true, block);
            l1.access(5, true, block, true, owner, true);
            assert(l1.take_pf_feedback().empty());
            printf("host-order demand@100 issue@5: demand done %lu, redundant probe\n", completion);
        }
    }
    // Reverse-time demand consumption even when the producer has yet to issue.
    cache_t l1(64, 1, 64, 1, nullptr);
    l1.enable_pf_tracking();
    l1.access(90, true, block, true, owner, true);
    l1.access(10, true, block);
    check_feedback(l1, owner, true, true);
    puts("PASS demand@10 resolves host-installed probe@90");
}

void redundant_lru_touch() {
    for (bool send_probe : {false, true}) {
        cache_t l1(128, 2, 64, 1, nullptr);
        l1.enable_pf_tracking();
        l1.access(0, true, block, true, owner);       // ordinary B-Fetch owner X
        l1.access(1, true, block + 64, true);        // stride fill Y
        if (send_probe) {
            l1.access(2, true, block, true, owner + 4, true);
            assert(l1.take_pf_feedback().empty());
        }
        l1.access(3, true, block + 128);             // a third tag must evict X or Y
        if (send_probe) {
            assert(l1.take_pf_feedback().empty());   // Y has no B-Fetch owner
            l1.access(400, true, block);
            check_feedback(l1, owner, true, false);  // X survived
        } else {
            check_feedback(l1, owner, false, false); // X lost, before arrival
        }
    }
    puts("PASS redundant probe's LRU promotion flips a different owner's eventual feedback");
}

void lower_level_merge() {
    // 64B L1D lines share a 128B LLC block and one memory transaction.
    mem_bandwidth_t bus(10);
    cache_t ll(128, 1, 128, 2, nullptr);
    ll.set_mem_bandwidth(&bus);
    cache_t l1(128, 2, 64, 1, &ll);
    l1.enable_pf_tracking();
    l1.access(10, true, block, true, owner);
    l1.access(11, true, block + 64, true, owner + 4, true);
    assert(bus.requests == 1);
    l1.access(500, true, block + 64);
    check_feedback(l1, owner + 4, true, true);
    puts("PASS independent L1 probe feedback on a merged, ordinary-origin LLC transfer");
}

int main() {
    mixed_owners();
    lru_invalid();
    host_order();
    redundant_lru_touch();
    lower_level_merge();
    mem_bandwidth_t bus(20);
    auto first = bus.reserve(19);
    auto second = bus.reserve(20);
    assert(first == 19 && second == 20);
    puts("PASS -W20 permits memory starts at cycles 19 and 20 (adjacent buckets)");
}
